"""Historique.

Deux niveaux :
- dans le dépôt (data/historique/AAAA-MM.csv) : la moyenne quotidienne par
  département et par carburant, plus la moyenne nationale (zone FR). Une ligne
  par jour et par zone, environ 2 Mo par an ;
- hors dépôt (.cache/jours/) : les prix de chaque station sur les 30 derniers
  jours, extraits des fichiers /jour/ et recalculés à chaque build. Ils servent
  aux courbes par commune.
"""

import csv
import glob
import json
import os
from datetime import datetime, timedelta

from .sources import ORDRE

# Un prix plus vieux que ce nombre de jours n'entre ni dans les moyennes ni dans
# les « moins cher ». Voir le README pour la mesure qui a fixé ce seuil.
FRAICHEUR_JOURS = 7
# Nombre minimal de prix frais pour publier une moyenne de département.
MIN_PRIX_MOYENNE_DEP = 3


def est_frais(maj, reference):
    return maj is not None and maj >= reference - timedelta(days=FRAICHEUR_JOURS)


def compacter(stations):
    """Réduit un flux parsé à ce qui sert à l'historique."""
    p, m, r = {}, {}, {}
    for sid, st in stations.items():
        if st.get("fermee"):
            continue
        if st["prix"]:
            p[sid] = {c: [v, maj.strftime("%Y-%m-%d %H:%M")] for c, (v, maj) in st["prix"].items()}
        m[sid] = [st["cp"], st["ville"], st["lat"], st["lon"]]
        rup = []
        for c, (_typ, debut) in st["ruptures"].items():
            if c in st["prix"] and (debut is None or debut >= st["prix"][c][1]):
                rup.append(c)
        if rup:
            r[sid] = rup
    return {"p": p, "m": m, "r": r}


def lire_jour_compact(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    prix = {}
    for sid, carbs in d["p"].items():
        ruptures = set(d.get("r", {}).get(sid, []))
        prix[sid] = {
            c: (v, datetime.strptime(maj, "%Y-%m-%d %H:%M"))
            for c, (v, maj) in carbs.items()
            if c not in ruptures
        }
    return prix, d["m"]


def prix_frais_du_jour(prix, jour):
    """Prix frais à la fin de la journée `jour` (date)."""
    fin = datetime(jour.year, jour.month, jour.day, 23, 59, 59)
    out = {}
    for sid, carbs in prix.items():
        f = {c: v for c, (v, maj) in carbs.items() if est_frais(maj, fin) and maj <= fin}
        if f:
            out[sid] = f
    return out


def moyennes(prix_frais, station_dep, min_dep=MIN_PRIX_MOYENNE_DEP):
    """{zone: {carburant: moyenne}} pour chaque département et la France (FR)."""
    acc = {}
    for sid, carbs in prix_frais.items():
        dep = station_dep.get(sid)
        if not dep:
            continue
        for c, v in carbs.items():
            for zone in (dep, "FR"):
                acc.setdefault(zone, {}).setdefault(c, []).append(v)
    out = {}
    for zone, carbs in acc.items():
        mini = 20 if zone == "FR" else min_dep
        out[zone] = {c: round(sum(vs) / len(vs), 4) for c, vs in carbs.items() if len(vs) >= mini}
    return out


def lire_historique(dossier):
    """{date iso: {zone: {carburant: moyenne}}}"""
    h = {}
    for path in sorted(glob.glob(os.path.join(dossier, "*.csv"))):
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                vals = {c: float(row[c]) for c in ORDRE if row.get(c)}
                h.setdefault(row["date"], {})[row["zone"]] = vals
    return h


def ecrire_historique(dossier, historique, mois_a_ecrire):
    """Réécrit les fichiers mensuels donnés. Renvoie la liste des fichiers modifiés."""
    os.makedirs(dossier, exist_ok=True)
    modifies = []
    for mois in sorted(mois_a_ecrire):
        lignes = ["date,zone," + ",".join(ORDRE)]
        for d in sorted(k for k in historique if k.startswith(mois)):
            zones = historique[d]
            for zone in sorted(zones, key=lambda z: (z != "FR", z)):
                vals = zones[zone]
                lignes.append(",".join([d, zone] + ["%.4f" % vals[c] if c in vals else "" for c in ORDRE]))
        contenu = "\n".join(lignes) + "\n"
        path = os.path.join(dossier, mois + ".csv")
        ancien = None
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                ancien = f.read()
        if ancien != contenu:
            with open(path, "w", encoding="utf-8") as f:
                f.write(contenu)
            modifies.append(path)
    return modifies
