#!/usr/bin/env python3
"""Génère carburants.sillapps.com dans _site/.

Usage :
  python3 build.py               télécharge les flux et construit le site
  python3 build.py --hors-ligne  n'utilise que le cache local (.cache/)

Bibliothèque standard uniquement. Voir README.md.
"""

import argparse
import csv
import glob
import hashlib
import json
import os
import shutil
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from carburants import communes as CM
from carburants import historique as H
from carburants import modele as M
from carburants import rendu as R
from carburants import sources as S

PARIS = ZoneInfo("Europe/Paris")
RACINE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(RACINE, ".cache")
DATA = os.path.join(RACINE, "data")
STATIC = os.path.join(RACINE, "static")
DOMAINE = "carburants.sillapps.com"
# Au-delà, le build échoue (et le site en ligne garde la version précédente).
AGE_MAX_HEURES = 48
JOURS_HISTO = 30
# Date de dernière modification du texte des pages fixes (pour le sitemap).
PAGES_FIXES_MAJ = {"/methode/": "2026-12-08", "/pourquoi-les-prix-varient/": "2026-12-08",
                   "/a-propos/": "2026-12-08", "/mentions-legales/": "2026-11-30", "/confidentialite/": "2026-11-30"}


def log(*a):
    print(*a, flush=True)


def lire_departements():
    deps = {}
    with open(os.path.join(DATA, "departements.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            deps[row["code"]] = {"nom": row["nom"], "slug": row["slug"]}
    return deps


def lire_corrections():
    path = os.path.join(DATA, "corrections-stations.csv")
    out = {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("station") and row.get("insee"):
                    out[row["station"].strip()] = row["insee"].strip()
    return out


def instantane(hors_ligne):
    """Flux instantané : téléchargé, sinon la dernière copie valide du cache."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, "instantane.xml")
    if not hors_ligne:
        for essai in range(3):
            try:
                xml = S.xml_du_zip(S.telecharger(S.URL_INSTANTANE))
                stations = S.parse_pdv(xml)
                if len(stations) < 5000:
                    raise ValueError("flux trop court (%d stations)" % len(stations))
                with open(path, "wb") as f:
                    f.write(xml)
                return stations, "téléchargé"
            except Exception as ex:  # noqa: BLE001 (on retombe sur le cache)
                log("instantané : échec %d : %s" % (essai + 1, ex))
                time.sleep(5 * (essai + 1))
    if not os.path.exists(path):
        raise SystemExit("Aucun flux instantané disponible (ni téléchargé ni en cache).")
    with open(path, "rb") as f:
        return S.parse_pdv(f.read()), "cache"


def ruptures(stations, hors_ligne):
    if any(st["ruptures"] for st in stations.values()):
        return "flux instantané"
    path = os.path.join(CACHE, "ruptures.json")
    data = None
    if not hors_ligne:
        try:
            data = S.telecharger(S.URL_RUPTURES, timeout=90)
            with open(path, "wb") as f:
                f.write(data)
        except Exception as ex:  # noqa: BLE001
            log("ruptures : échec API : %s" % ex)
    if data is None and os.path.exists(path) and time.time() - os.path.getmtime(path) < 86400:
        with open(path, "rb") as f:
            data = f.read()
    if data is None:
        return None
    rs = S.parse_ruptures_api(data)
    for sid, r in rs.items():
        if sid in stations:
            stations[sid]["ruptures"] = r
    return "API data.economie.gouv.fr"


def jours_compacts(jours, hors_ligne):
    """S'assure que .cache/jours/AAAAMMJJ.json existe pour chaque jour passé."""
    dossier = os.path.join(CACHE, "jours")
    os.makedirs(dossier, exist_ok=True)
    garder = {j.strftime("%Y%m%d") for j in jours}
    for p in glob.glob(os.path.join(dossier, "*.json")):
        if os.path.basename(p)[:8] not in garder:
            os.remove(p)
    dispo = {}
    for j in jours:
        ymd = j.strftime("%Y%m%d")
        path = os.path.join(dossier, ymd + ".json")
        if not os.path.exists(path) and not hors_ligne:
            try:
                xml = S.xml_du_zip(S.telecharger(S.URL_JOUR.format(ymd=ymd), timeout=90))
                st = S.parse_pdv(xml)
                if len(st) < 5000:
                    raise ValueError("journée incomplète (%d stations)" % len(st))
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(H.compacter(st), f, ensure_ascii=False, separators=(",", ":"))
                log("jour %s : %d stations" % (ymd, len(st)))
            except Exception as ex:  # noqa: BLE001
                log("jour %s : indisponible (%s)" % (ymd, ex))
        if os.path.exists(path):
            dispo[j] = path
    return dispo


def charger_geo(hors_ligne):
    dossier = os.path.join(CACHE, "geo")
    for nom in ("communes.json", "deleguees.json"):
        path = os.path.join(dossier, nom)
        if os.path.exists(path) and time.time() - os.path.getmtime(path) > 30 * 86400 and not hors_ligne:
            os.remove(path)
    try:
        return CM.charger_geo(dossier, S.telecharger)
    except Exception as ex:  # noqa: BLE001
        log("référentiel des communes indisponible : %s" % ex)
        return None


def ecrire(chemin_site, rel, contenu):
    path = os.path.join(chemin_site, rel.lstrip("/"))
    if rel.endswith("/"):
        path = os.path.join(path, "index.html")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(contenu, bytes) else "w"
    with open(path, mode, **({} if mode == "wb" else {"encoding": "utf-8"})) as f:
        f.write(contenu)
    return path


def iso_paris(dt):
    return dt.replace(tzinfo=PARIS).isoformat(timespec="seconds")


def construire(sortie, hors_ligne=False, now_tz=None):
    t0 = time.time()
    now_tz = now_tz or datetime.now(PARIS)
    now = now_tz.replace(tzinfo=None)

    stations, origine = instantane(hors_ligne)
    majs = [maj for st in stations.values() for (_v, maj) in st["prix"].values() if maj <= now + timedelta(hours=1)]
    data_maj = max(majs)
    age = (now - data_maj).total_seconds() / 3600
    log("instantané (%s) : %d stations, dernier prix le %s (%.1f h)" % (origine, len(stations), data_maj, age))
    if age > AGE_MAX_HEURES:
        raise SystemExit("Données de plus de %d h : build arrêté, le site garde la version précédente." % AGE_MAX_HEURES)
    src_rupt = ruptures(stations, hors_ligne)
    log("ruptures : %s" % (src_rupt or "indisponibles"))

    today = now.date()
    jours_30 = [today - timedelta(days=JOURS_HISTO - 1 - i) for i in range(JOURS_HISTO)]
    passes = jours_30[:-1]
    dispo = jours_compacts(passes, hors_ligne)
    jours_data = {}
    for j, p in sorted(dispo.items()):
        jours_data[j] = H.lire_jour_compact(p)

    # Rattachement aux communes
    path_table = os.path.join(DATA, "stations-communes.csv")
    path_communes = os.path.join(DATA, "communes.csv")
    table = CM.lire_table(path_table)
    communes = CM.lire_communes_csv(path_communes)
    toutes = {}
    for _j, (_prix, metas) in jours_data.items():
        for sid, (cp, ville, lat, lon) in metas.items():
            toutes[sid] = {"cp": cp, "ville": ville, "lat": lat, "lon": lon}
    for sid, st in stations.items():
        toutes[sid] = st
    nouvelles, non_res = CM.rattacher(toutes, table, communes, lire_corrections(), lambda: charger_geo(hors_ligne))
    if nouvelles:
        CM.ecrire_table(path_table, table)
        CM.ecrire_communes_csv(path_communes, communes)
    log("rattachement : %d nouvelles, %d non résolues" % (nouvelles, len(non_res)))
    if non_res:
        log("  non résolues : %s" % ", ".join(sorted(non_res)[:20]))
    station_dep = {sid: communes[ins]["dep"] for sid, (ins, _m) in table.items() if ins in communes}
    station_insee = {sid: ins for sid, (ins, _m) in table.items()}

    # Historique du dépôt : moyennes quotidiennes par département
    dossier_h = os.path.join(DATA, "historique")
    hist = H.lire_historique(dossier_h)
    mois = set()
    series_communes = {}
    frais_par_jour = {}
    for j, (prix, _m) in jours_data.items():
        frais = H.prix_frais_du_jour(prix, j)
        frais_par_jour[j] = frais
        moy = H.moyennes(frais, station_dep)
        if moy and hist.get(j.isoformat()) != moy:
            hist[j.isoformat()] = moy
            mois.add(j.strftime("%Y-%m"))
        acc = {}
        for sid, carbs in frais.items():
            ins = station_insee.get(sid)
            if not ins:
                continue
            for k, v in carbs.items():
                acc.setdefault(ins, {}).setdefault(k, []).append(v)
        for ins, carbs in acc.items():
            series_communes.setdefault(ins, {})[j.isoformat()] = {k: sum(v) / len(v) for k, v in carbs.items()}
    modifies = H.ecrire_historique(dossier_h, hist, mois)
    for p in modifies:
        log("historique : %s mis à jour" % os.path.relpath(p, RACINE))

    deps_ref = lire_departements()
    res = generer_site(sortie, stations, table, communes, deps_ref, hist, series_communes, jours_30, data_maj, now,
                       frais_par_jour=frais_par_jour)
    res["historique_modifie"] = modifies
    res["duree"] = time.time() - t0
    log("pages : accueil 1, départements %d, communes %d, fixes 5 (+404). %.1f s" % (
        res["pages_dep"], res["pages_com"], res["duree"]))
    return res


def generer_site(sortie, stations, table, communes, deps_ref, hist, series_communes, jours_30, data_maj, now,
                 frais_par_jour=None):
    """Écrit le site complet dans `sortie` à partir des données déjà chargées.

    `frais_par_jour` : {date: {station: {carburant: prix}}}, prix frais en fin de journée
    sur les jours passés (sert aux phrases sur les 30 derniers jours).
    """
    m = M.construire(stations, table, communes, deps_ref, now)
    with open(os.path.join(STATIC, "style.css"), "rb") as f:
        css_version = hashlib.sha1(f.read()).hexdigest()[:8]
    ctx = {
        "now": now,
        "data_maj": data_maj,
        "data_maj_tz": data_maj.replace(tzinfo=PARIS),
        "historique": hist,
        "jours_30": jours_30,
        "series_communes": series_communes,
        "frais_par_jour": frais_par_jour or {},
        "css_version": css_version,
        "debut_historique": min((datetime.fromisoformat(d).date() for d in hist), default=None),
    }
    pages_com = [c for c in m["communes"].values() if c["page"]]
    pages_dep = [d for d in m["deps"].values() if d["page"]]
    ctx["nb_pages_communes"] = len(pages_com)

    if os.path.exists(sortie):
        shutil.rmtree(sortie)
    os.makedirs(sortie)
    shutil.copytree(STATIC, sortie, dirs_exist_ok=True)
    sitemap = []

    def lastmod(liste):
        majs = [s["statuts"][k][2] for s in liste for k in s["statuts"] if s["statuts"][k][0] in ("frais", "ancien")]
        majs = [x for x in majs if x <= now + timedelta(hours=1)]
        return iso_paris(max(majs)) if majs else iso_paris(data_maj)

    ecrire(sortie, "/", R.accueil(m, ctx))
    sitemap.append(("/", iso_paris(data_maj)))
    for d in sorted(pages_dep, key=lambda d: d["chemin"]):
        ecrire(sortie, d["chemin"], R.page_departement(m, d, ctx))
        sitemap.append((d["chemin"], lastmod(d["stations"])))
    for c in sorted(pages_com, key=lambda c: c["chemin"]):
        ecrire(sortie, c["chemin"], R.page_commune(m, c, ctx))
        if c["indexer"]:
            sitemap.append((c["chemin"], lastmod(c["stations"])))
    for chemin, fn in (("/methode/", R.page_methode),
                       ("/pourquoi-les-prix-varient/", lambda ctx: R.page_prix_varient(m, ctx)),
                       ("/a-propos/", R.page_a_propos), ("/mentions-legales/", R.page_legale),
                       ("/confidentialite/", R.page_confidentialite)):
        ecrire(sortie, chemin, fn(ctx))
        sitemap.append((chemin, PAGES_FIXES_MAJ[chemin]))
    ecrire(sortie, "/404.html", R.page_404(ctx))

    recherche = [[c["nom"], c["chemin"], c["dep"]] for c in sorted(pages_com, key=lambda c: (c["nom"], c["dep"]))]
    ecrire(sortie, "/communes.json", json.dumps(recherche, ensure_ascii=False, separators=(",", ":")))
    ecrire(sortie, "/CNAME", DOMAINE + "\n")
    ecrire(sortie, "/robots.txt", "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % R.BASE)
    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for chemin, lm in sitemap:
        xml.append("<url><loc>%s%s</loc><lastmod>%s</lastmod></url>" % (R.BASE, chemin, lm))
    xml.append("</urlset>")
    ecrire(sortie, "/sitemap.xml", "\n".join(xml) + "\n")
    return {"m": m, "ctx": ctx, "pages_dep": len(pages_dep), "pages_com": len(pages_com)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--hors-ligne", action="store_true", help="n'utiliser que le cache local")
    ap.add_argument("--sortie", default=os.path.join(RACINE, "_site"))
    args = ap.parse_args(argv)
    construire(args.sortie, hors_ligne=args.hors_ligne)


if __name__ == "__main__":
    main()
