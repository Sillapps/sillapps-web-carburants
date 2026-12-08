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
import random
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


# ------------------------------------------------------------ analyses des 30 jours
# Elles servent aux phrases des pages de commune et de département (texte.py).
# Les prix utilisés sont les prix frais en fin de journée de chaque station.

# Jour de la semaine le moins cher. Un jour n'est retenu que si, chaque semaine, son prix
# est sous la moyenne des 7 jours qui l'entourent, d'au moins JDS_ECART_MIN en moyenne et
# JDS_AVANCE_MIN de mieux que le deuxième jour, et si ce résultat ne sort presque jamais
# (JDS_P_MAX) quand on redistribue les mêmes écarts au hasard entre les jours (test de permutation).
# Mesure du 08/12/2026 sur 29 jours : 25 communes sur 1 289 pour le gazole et 43 sur 1 137
# pour l'E10 passent, aucun département ; avec des jours mélangés au hasard dans chaque
# semaine, 0 à 2 communes passent. Sans ce test, une commune sur quatre aurait eu une phrase
# due au hasard.
JDS_SEMAINES_MIN = 3
JDS_ECART_MIN = 0.003
JDS_AVANCE_MIN = 0.002
JDS_PERMUTATIONS = 200
JDS_P_MAX = 0.01
# Station la moins chère : jours où au moins deux stations ont un prix frais.
MEME_STATION_JOURS_MIN = 10


def par_jour(frais_par_jour, ids, carb):
    """{date: {station: prix}} pour ces stations et ce carburant (jours sans prix omis)."""
    out = {}
    for j, frais in frais_par_jour.items():
        jour = {}
        for sid in ids:
            v = frais.get(sid, {}).get(carb)
            if v is not None:
                jour[sid] = v
        if jour:
            out[j] = jour
    return out


def moyenne_panel(pj, nb_jours):
    """Moyenne quotidienne des stations qui ont un prix frais chacun des `nb_jours` jours.

    Garder les mêmes stations tout le mois évite qu'une station qui entre ou sort
    (prix devenu ancien) fasse bouger la moyenne sans que les prix aient changé.
    """
    if len(pj) < nb_jours or not pj:
        return {}
    ids = set.intersection(*(set(v) for v in pj.values()))
    if not ids:
        return {}
    return {j: sum(v[s] for s in ids) / len(ids) for j, v in pj.items()}


def _jds_critere(ecarts):
    """(jour, écart moyen) si un jour passe les seuils, sinon None. `ecarts` : {jour: [écarts]}."""
    if len(ecarts) < 7 or min(len(x) for x in ecarts.values()) < JDS_SEMAINES_MIN:
        return None
    moy = {wd: sum(x) / len(x) for wd, x in ecarts.items()}
    rang = sorted(moy, key=lambda wd: (moy[wd], wd))
    best, second = rang[0], rang[1]
    if moy[best] > -JDS_ECART_MIN or moy[second] - moy[best] < JDS_AVANCE_MIN:
        return None
    if any(x >= 0 for x in ecarts[best]):
        return None
    return best, moy[best]


def jour_le_moins_cher(serie):
    """(jour 0-6, écart moyen, semaines) si un jour de la semaine est nettement le moins cher, sinon None.

    `serie` : {date: prix moyen en fin de journée}. Chaque prix est comparé à la moyenne
    des 7 jours qui l'entourent (3 avant, 3 après), ce qui retire la tendance du mois.
    """
    obs = []
    for j, v in sorted(serie.items()):
        fen = [serie.get(j + timedelta(days=i)) for i in range(-3, 4)]
        if any(x is None for x in fen):
            continue
        obs.append((j.weekday(), v - sum(fen) / 7))
    ecarts = {}
    for wd, r in obs:
        ecarts.setdefault(wd, []).append(r)
    res = _jds_critere(ecarts)
    if res is None:
        return None
    best, ecart = res
    # Test de permutation, avec un tirage fixe pour que deux builds donnent la même phrase.
    rng = random.Random(0)
    jours = [wd for wd, _r in obs]
    valeurs = [r for _wd, r in obs]
    aussi_bas = 0
    for _ in range(JDS_PERMUTATIONS):
        rng.shuffle(valeurs)
        e2 = {}
        for wd, r in zip(jours, valeurs):
            e2.setdefault(wd, []).append(r)
        r2 = _jds_critere(e2)
        if r2 is not None and r2[1] <= ecart:
            aussi_bas += 1
    if aussi_bas / JDS_PERMUTATIONS > JDS_P_MAX:
        return None
    return best, ecart, len(ecarts[best])


def plus_souvent_moins_chere(pj):
    """Station qui a eu le prix le plus bas le plus souvent (égalités comprises).

    Renvoie (station, jours, jours comparables, jours à égalité) ou None. Seuls comptent
    les jours où au moins deux stations ont un prix frais.
    """
    compte, egal = {}, {}
    n = 0
    for _j, prix in pj.items():
        if len(prix) < 2:
            continue
        n += 1
        vmin = min(prix.values())
        mins = [s for s, v in prix.items() if abs(v - vmin) < 0.0005]
        for s in mins:
            compte[s] = compte.get(s, 0) + 1
            if len(mins) > 1:
                egal[s] = egal.get(s, 0) + 1
    if n < MEME_STATION_JOURS_MIN or not compte:
        return None
    sid = max(sorted(compte), key=lambda s: (compte[s], -egal.get(s, 0)))
    return sid, compte[sid], n, egal.get(sid, 0)
