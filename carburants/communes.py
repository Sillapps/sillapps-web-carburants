"""Rattachement des stations aux communes INSEE.

Référentiel : geo.api.gouv.fr (Licence Ouverte). Le dépôt garde deux tables
compactes :
- data/communes.csv : les communes qui ont (ou ont eu) au moins une station ;
- data/stations-communes.csv : identifiant de station -> code INSEE, avec la méthode.
Une station inconnue est résolue avec le référentiel complet (téléchargé au
besoin), puis ajoutée aux tables. Des corrections à la main vont dans
data/corrections-stations.csv (prioritaires).
"""

import csv
import json
import math
import os
import re
import unicodedata

URL_GEO = (
    "https://geo.api.gouv.fr/communes?fields=nom,code,codesPostaux,codeDepartement,"
    "population,centre&format=json"
)
# Anciennes communes (déléguées ou associées) : beaucoup de stations déclarent
# encore le nom de leur ancienne commune (Malesherbes pour Le Malesherbois).
URL_DELEGUEES = "https://geo.api.gouv.fr/communes_associees_deleguees?fields=nom,code,chefLieu,codeDepartement"

# Au-delà, une station est trop loin du centre de la commune pour un rattachement
# par coordonnées seules.
DISTANCE_MAX_KM = 15.0


def normaliser(nom):
    """BOURG EN BRESSE, Bourg-en-Bresse, bourg en bresse cedex 2 -> BOURG EN BRESSE."""
    s = unicodedata.normalize("NFKD", nom or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).upper()
    s = s.replace("Œ", "OE").replace("Æ", "AE")
    s = re.sub(r"\bCEDEX\b.*$", "", s)
    s = re.sub(r"[^A-Z0-9]+", " ", s)
    s = re.sub(r"\b\d+\b", " ", s)
    s = re.sub(r"\bSTE\b", "SAINTE", s)
    s = re.sub(r"\bST\b", "SAINT", s)
    return " ".join(s.split())


def slugifier(nom):
    s = unicodedata.normalize("NFKD", nom or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("œ", "oe").replace("æ", "ae")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def distance_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def coord_plausible(lat, lon):
    return lat is not None and lon is not None and 41.0 <= lat <= 51.5 and -5.5 <= lon <= 10.0


def dep_du_cp(cp):
    """Départements possibles d'après le code postal (la Corse a deux départements)."""
    if cp.startswith("20"):
        return ["2A", "2B"]
    if cp.startswith("97"):
        return [cp[:3]]
    return [cp[:2]]


class Referentiel:
    """Communes indexées par code postal, département et nom normalisé."""

    def __init__(self, communes, deleguees=()):
        # communes : {insee: {nom, dep, cps: [..], lat, lon, pop}}
        # deleguees : [{nom, chefLieu}] (anciennes communes -> commune actuelle)
        self.communes = communes
        self.anciennes = {}
        for d in deleguees:
            if d.get("chefLieu") in communes:
                self.anciennes.setdefault(normaliser(d["nom"]), set()).add(d["chefLieu"])
        self.par_cp = {}
        self.par_dep = {}
        for code, c in communes.items():
            for cp in c["cps"]:
                self.par_cp.setdefault(cp, []).append(code)
            self.par_dep.setdefault(c["dep"], []).append(code)
            c["norm"] = normaliser(c["nom"])

    @classmethod
    def depuis_geo_api(cls, data, deleguees=()):
        communes = {}
        for c in data:
            centre = (c.get("centre") or {}).get("coordinates") or [None, None]
            communes[c["code"]] = {
                "nom": c["nom"],
                "dep": c["codeDepartement"],
                "cps": list(c.get("codesPostaux") or []),
                "lon": centre[0],
                "lat": centre[1],
                "pop": c.get("population") or 0,
            }
        return cls(communes, deleguees)

    def _plus_proche(self, codes, lat, lon):
        best, dmin = None, None
        for code in codes:
            c = self.communes[code]
            if c["lat"] is None:
                continue
            d = distance_km(lat, lon, c["lat"], c["lon"])
            if dmin is None or d < dmin:
                best, dmin = code, d
        return best, dmin

    def resoudre(self, cp, ville, lat, lon):
        """Renvoie (code INSEE, méthode) ou (None, raison)."""
        nom = normaliser(ville)
        gps = coord_plausible(lat, lon)
        cands = self.par_cp.get(cp, [])
        if len(cands) == 1:
            return cands[0], "cp"
        if cands:
            exact = [c for c in cands if self.communes[c]["norm"] == nom]
            if len(exact) == 1:
                return exact[0], "cp+nom"
            anc = [c for c in cands if c in self.anciennes.get(nom, ())]
            if len(anc) == 1:
                return anc[0], "cp+ancienne"
            prefixe = [c for c in cands if nom and self.communes[c]["norm"].startswith(nom + " ")]
            if len(prefixe) == 1:
                return prefixe[0], "cp+nom~"
            proches = [c for c in cands if nom and (nom in self.communes[c]["norm"] or self.communes[c]["norm"] in nom)]
            if len(proches) == 1:
                return proches[0], "cp+nom~"
            if gps:
                code, d = self._plus_proche(proches or cands, lat, lon)
                if code and d <= DISTANCE_MAX_KM:
                    return code, "cp+gps"
            # Sans coordonnées : la commune la plus peuplée du code postal portant le nom.
            if exact:
                return max(exact, key=lambda c: self.communes[c]["pop"]), "cp+nom"
            return None, "ambigu"
        # Code postal inconnu (CEDEX, coquille) : nom dans le département, puis coordonnées.
        deps = dep_du_cp(cp)
        dans_dep = [c for d in deps for c in self.par_dep.get(d, [])]
        exact = [c for c in dans_dep if self.communes[c]["norm"] == nom]
        if len(exact) == 1:
            return exact[0], "dep+nom"
        anc = [c for c in self.anciennes.get(nom, ()) if self.communes[c]["dep"] in deps]
        if len(anc) == 1:
            return anc[0], "dep+ancienne"
        if gps:
            code, d = self._plus_proche(exact or dans_dep, lat, lon)
            if code and d <= DISTANCE_MAX_KM:
                return code, "dep+gps"
        return None, "introuvable"


def lire_communes_csv(path):
    communes = {}
    if not os.path.exists(path):
        return communes
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            communes[row["insee"]] = {
                "nom": row["nom"],
                "dep": row["dep"],
                "cps": row["cps"].split() if row["cps"] else [],
                "lat": float(row["lat"]) if row["lat"] else None,
                "lon": float(row["lon"]) if row["lon"] else None,
                "pop": int(row["pop"] or 0),
            }
    return communes


def ecrire_communes_csv(path, communes):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["insee", "nom", "dep", "cps", "lat", "lon", "pop"])
        for code in sorted(communes):
            c = communes[code]
            w.writerow([
                code, c["nom"], c["dep"], " ".join(c["cps"]),
                "" if c["lat"] is None else "%.4f" % c["lat"],
                "" if c["lon"] is None else "%.4f" % c["lon"],
                c["pop"],
            ])


def lire_table(path):
    table = {}
    if not os.path.exists(path):
        return table
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            table[row["station"]] = (row["insee"], row.get("methode", ""))
    return table


def ecrire_table(path, table):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["station", "insee", "methode"])
        for sid in sorted(table, key=lambda s: int(s) if s.isdigit() else 0):
            insee, methode = table[sid]
            w.writerow([sid, insee, methode])


def rattacher(stations, table, communes, corrections, charger_referentiel):
    """Complète `table` et `communes` pour les stations inconnues.

    charger_referentiel() renvoie un Referentiel complet ; il n'est appelé que
    s'il y a des stations à résoudre. Renvoie (nouvelles, non_resolues).
    """
    nouvelles, non_resolues = 0, []
    ref = None
    for sid, st in stations.items():
        if sid in corrections:
            if table.get(sid, (None,))[0] != corrections[sid]:
                table[sid] = (corrections[sid], "correction")
                nouvelles += 1
            if corrections[sid] in communes:
                continue
        elif sid in table and (table[sid][0] in communes or table[sid][1] == "introuvable"):
            continue
        if ref is None:
            ref = charger_referentiel()
            if ref is None:
                non_resolues = [s for s in stations if s not in table]
                return nouvelles, non_resolues
        if sid in corrections:
            code, methode = corrections[sid], "correction"
        else:
            code, methode = ref.resoudre(st["cp"], st["ville"], st["lat"], st["lon"])
        if code is None or code not in ref.communes:
            # Gardée dans la table pour ne pas recharger le référentiel à chaque build.
            table[sid] = ("", "introuvable")
            non_resolues.append(sid)
            nouvelles += 1
            continue
        table[sid] = (code, methode)
        c = ref.communes[code]
        communes[code] = {k: c[k] for k in ("nom", "dep", "cps", "lat", "lon", "pop")}
        nouvelles += 1
    return nouvelles, non_resolues


def charger_geo(dossier, telecharger):
    """Référentiel complet, depuis le cache local (dossier) ou geo.api.gouv.fr."""
    os.makedirs(dossier, exist_ok=True)
    out = []
    for nom, url in (("communes.json", URL_GEO), ("deleguees.json", URL_DELEGUEES)):
        path = os.path.join(dossier, nom)
        if not os.path.exists(path):
            data = telecharger(url, timeout=120)
            json.loads(data)
            with open(path, "wb") as f:
                f.write(data)
        with open(path, encoding="utf-8") as f:
            out.append(json.load(f))
    return Referentiel.depuis_geo_api(out[0], out[1])
