"""Assemble stations, communes et départements, et calcule ce que les pages affichent."""

from datetime import timedelta

from .communes import distance_km, slugifier
from .historique import MIN_PRIX_MOYENNE_DEP, est_frais
from .sources import ORDRE

# Une commune a sa page si au moins ce nombre de stations y affichent un prix frais.
SEUIL_COMMUNE = 2
# Une page de commune n'est indexée par les moteurs de recherche que si au moins ce nombre
# de stations y ont un prix frais pour un même carburant (sinon il n'y a rien à comparer) :
# elle reste en ligne, en noindex, et sort du sitemap.
SEUIL_COMPARAISON = 2
# Un département a sa page s'il a au moins ce nombre de stations avec un prix frais.
SEUIL_DEPARTEMENT = 5
# Nombre de stations dans les listes « moins chères » d'un département.
TOP_DEP = 10
# Communes voisines affichées sur une page de commune.
NB_VOISINES = 6
RAYON_VOISINES_KM = 25.0


def statut(st, carb, now):
    """('frais'|'ancien', valeur, maj) ou ('rupture', type, debut) ou None (non vendu)."""
    p = st["prix"].get(carb)
    r = st["ruptures"].get(carb)
    if r is not None:
        typ, debut = r
        if p is None or debut is None or debut >= p[1]:
            if typ == "temporaire":
                return ("rupture", typ, debut)
            return None
    if p is None:
        return None
    v, maj = p
    return ("frais" if est_frais(maj, now) else "ancien", v, maj)


def _moy(vals):
    return sum(vals) / len(vals) if vals else None


def construire(stations, table, communes, departements, now):
    """Renvoie le modèle complet du site pour l'instant `now` (heure de Paris)."""
    m = {"now": now, "communes": {}, "deps": {}, "stations": []}
    for code, d in departements.items():
        m["deps"][code] = {
            "code": code, "nom": d["nom"], "slug": d["slug"],
            "stations": [], "communes": [],
        }
    for sid, st in stations.items():
        if st.get("fermee") or sid not in table:
            continue
        insee = table[sid][0]
        c = communes.get(insee)
        if c is None or c["dep"] not in m["deps"]:
            continue
        s = dict(st)
        s["insee"] = insee
        s["dep"] = c["dep"]
        s["statuts"] = {k: statut(st, k, now) for k in ORDRE}
        s["statuts"] = {k: v for k, v in s["statuts"].items() if v is not None}
        if not s["statuts"]:
            continue
        s["frais"] = any(v[0] == "frais" for v in s["statuts"].values())
        m["stations"].append(s)
        com = m["communes"].get(insee)
        if com is None:
            com = m["communes"][insee] = {
                "insee": insee, "nom": c["nom"], "dep": c["dep"], "lat": c["lat"], "lon": c["lon"],
                "pop": c["pop"], "stations": [],
            }
            m["deps"][c["dep"]]["communes"].append(insee)
        com["stations"].append(s)
        m["deps"][c["dep"]]["stations"].append(s)

    def stats(liste):
        moy, mini = {}, {}
        for k in ORDRE:
            fr = [(s["statuts"][k][1], s) for s in liste if s["statuts"].get(k, ("",))[0] == "frais"]
            if fr:
                fr.sort(key=lambda t: (t[0], -t[1]["statuts"][k][2].timestamp()))
                moy[k] = (_moy([v for v, _s in fr]), len(fr))
                mini[k] = [s for _v, s in fr]
        return moy, mini

    # France
    m["nat"], _ = stats(m["stations"])
    # Départements
    for code, d in list(m["deps"].items()):
        d["moy"], d["mini"] = stats(d["stations"])
        d["moy"] = {k: v for k, v in d["moy"].items() if v[1] >= MIN_PRIX_MOYENNE_DEP}
        d["nb_frais"] = sum(1 for s in d["stations"] if s["frais"])
        d["page"] = d["nb_frais"] >= SEUIL_DEPARTEMENT
        pts = [(s["lat"], s["lon"]) for s in d["stations"] if s["lat"] and 41 < s["lat"] < 52]
        d["centre"] = (_moy([p[0] for p in pts]), _moy([p[1] for p in pts])) if pts else None
    # Communes
    slugs_pris = {}
    for insee in sorted(m["communes"], key=lambda i: (-m["communes"][i]["pop"], i)):
        com = m["communes"][insee]
        com["moy"], com["mini"] = stats(com["stations"])
        com["nb_frais"] = sum(1 for s in com["stations"] if s["frais"])
        com["page"] = com["nb_frais"] >= SEUIL_COMMUNE and m["deps"][com["dep"]]["page"]
        com["indexer"] = com["page"] and max((len(v) for v in com["mini"].values()), default=0) >= SEUIL_COMPARAISON
        slug = slugifier(com["nom"])
        cle = (com["dep"], slug)
        if cle in slugs_pris:
            slug = "%s-%s" % (slug, insee)
        slugs_pris[(com["dep"], slug)] = insee
        com["slug"] = slug
        com["chemin"] = "/%s/%s/" % (m["deps"][com["dep"]]["slug"], slug)
        com["stations"].sort(key=lambda s: (s["adresse"].lower(), s["id"]))
    for d in m["deps"].values():
        d["chemin"] = "/%s/" % d["slug"]
        d["communes"].sort(key=lambda i: m["communes"][i]["nom"])

    # Voisines : communes avec page, par distance au centre de la commune.
    pages = [c for c in m["communes"].values() if c["page"] and c["lat"] is not None]
    for com in pages:
        cands = []
        for o in pages:
            if o is com:
                continue
            if abs(o["lat"] - com["lat"]) > 0.5 or abs(o["lon"] - com["lon"]) > 0.7:
                continue
            dkm = distance_km(com["lat"], com["lon"], o["lat"], o["lon"])
            if dkm <= RAYON_VOISINES_KM:
                cands.append((dkm, o["insee"]))
        cands.sort()
        com["voisines"] = cands[:NB_VOISINES]
    # Départements voisins : les plus proches par centre des stations.
    avec_centre = [d for d in m["deps"].values() if d["page"] and d["centre"]]
    for d in avec_centre:
        ds = sorted(
            (distance_km(d["centre"][0], d["centre"][1], o["centre"][0], o["centre"][1]), o["code"])
            for o in avec_centre if o is not d
        )
        d["voisins"] = [code for _d, code in ds[:5]]
    return m


def veille(now):
    return (now - timedelta(days=1)).date().isoformat()
