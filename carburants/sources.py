"""Lecture des flux officiels prix-carburants.gouv.fr (Licence Ouverte v2.0).

Le flux est un XML ISO-8859-1 : un <pdv> par station, avec code postal, ville
(texte libre), adresse, coordonnées (degrés x 100 000), un <prix> par carburant
et, selon les fichiers, des <rupture> et <fermeture>. Il n'y a ni nom ni
enseigne de station : on désigne une station par son adresse et sa commune.
"""

import io
import json
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime

URL_INSTANTANE = "https://donnees.roulez-eco.fr/opendata/instantane"
URL_JOUR = "https://donnees.roulez-eco.fr/opendata/jour/{ymd}"
URL_RUPTURES = (
    "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/"
    "prix-des-carburants-en-france-flux-instantane-v2/exports/json?select=id,rupture"
)
USER_AGENT = "carburants.sillapps.com (site statique, build quotidien)"

# Identifiants du flux -> clé interne. L'ordre est celui de l'affichage.
CARBURANTS = {
    "1": "gazole",
    "5": "e10",
    "6": "sp98",
    "2": "sp95",
    "3": "e85",
    "4": "gplc",
}
ORDRE = ["gazole", "e10", "sp98", "sp95", "e85", "gplc"]
NOMS = {
    "gazole": "Gazole",
    "e10": "SP95-E10",
    "sp98": "SP98",
    "sp95": "SP95",
    "e85": "E85",
    "gplc": "GPLc",
}
NOMS_FLUX = {"Gazole": "gazole", "E10": "e10", "SP98": "sp98", "SP95": "sp95", "E85": "e85", "GPLc": "gplc"}

# Un prix hors de ces bornes est une erreur de saisie (0,001 EUR, 9,999 EUR...).
BORNES = {
    "gazole": (1.0, 3.5),
    "e10": (1.0, 3.5),
    "sp98": (1.0, 3.5),
    "sp95": (1.0, 3.5),
    "e85": (0.4, 2.0),
    "gplc": (0.5, 2.5),
}


def telecharger(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if r.status != 200:
            raise IOError("HTTP %s pour %s" % (r.status, url))
        return r.read()


def xml_du_zip(data):
    """Renvoie le contenu du premier .xml d'une archive ZIP."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        noms = [n for n in z.namelist() if n.lower().endswith(".xml")]
        if not noms:
            raise ValueError("archive sans fichier XML")
        return z.read(noms[0])


def lire_date(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.strip().replace("T", " ")[:19])
    except ValueError:
        return None


def _coord(v):
    try:
        return float(v) / 100000.0
    except (TypeError, ValueError):
        return None


def parse_pdv(xml_bytes):
    """Parse un flux (instantané ou journée). Renvoie {id: station}.

    station = {
      id, cp, ville, adresse, lat, lon, autoroute (bool),
      prix: {carburant: (valeur, datetime maj heure de Paris)},
      ruptures: {carburant: (type, datetime debut)}   # ruptures en cours
      fermee: bool (fermeture définitive ou temporaire en cours)
    }
    """
    stations = {}
    for _ev, el in ET.iterparse(io.BytesIO(xml_bytes), events=("end",)):
        if el.tag != "pdv":
            continue
        sid = el.get("id")
        st = {
            "id": sid,
            "cp": (el.get("cp") or "").strip().zfill(5),
            "ville": (el.findtext("ville") or "").strip(),
            "adresse": " ".join((el.findtext("adresse") or "").split()),
            "lat": _coord(el.get("latitude")),
            "lon": _coord(el.get("longitude")),
            "autoroute": el.get("pop") == "A",
            "prix": {},
            "ruptures": {},
            "fermee": False,
        }
        for p in el.findall("prix"):
            carb = CARBURANTS.get(p.get("id") or "")
            if not carb:
                carb = NOMS_FLUX.get(p.get("nom") or "")
            if not carb:
                continue
            try:
                val = float(p.get("valeur"))
            except (TypeError, ValueError):
                continue
            # Anciens fichiers : prix en millièmes d'euro (1923 pour 1,923).
            if val > 100:
                val = val / 1000.0
            maj = lire_date(p.get("maj"))
            if maj is None:
                continue
            lo, hi = BORNES[carb]
            if not (lo <= val <= hi):
                continue
            st["prix"][carb] = (round(val, 3), maj)
        for r in el.findall("rupture"):
            carb = CARBURANTS.get(r.get("id") or "") or NOMS_FLUX.get(r.get("nom") or "")
            if carb and not (r.get("fin") or "").strip():
                st["ruptures"][carb] = ((r.get("type") or "temporaire").strip(), lire_date(r.get("debut")))
        for f in el.findall("fermeture"):
            if not (f.get("fin") or "").strip():
                st["fermee"] = True
        stations[sid] = st
        el.clear()
    return stations


def parse_ruptures_api(json_bytes):
    """Export JSON de l'API v2 (champs id et rupture). Renvoie {id: {carburant: (type, debut)}}."""
    out = {}
    for rec in json.loads(json_bytes):
        raw = rec.get("rupture")
        if not raw:
            continue
        try:
            items = json.loads(raw) if isinstance(raw, str) else raw
        except ValueError:
            continue
        if isinstance(items, dict):
            items = [items]
        rs = {}
        for r in items:
            carb = CARBURANTS.get(str(r.get("@id"))) or NOMS_FLUX.get(r.get("@nom") or "")
            if carb and not (r.get("@fin") or "").strip():
                rs[carb] = ((r.get("@type") or "temporaire").strip(), lire_date(r.get("@debut")))
        if rs:
            out[str(rec.get("id"))] = rs
    return out
