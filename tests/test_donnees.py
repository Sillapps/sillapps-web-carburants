"""Parsing des flux, rattachement aux communes, historique."""

import csv
import json
import os
import tempfile
import unittest
from datetime import date, datetime

from carburants import communes as CM
from carburants import historique as H
from carburants import modele as M
from carburants import sources as S
from carburants import texte as T

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def lire(nom, mode="rb"):
    with open(os.path.join(FIX, nom), mode) as f:
        return f.read()


class TestSources(unittest.TestCase):
    def test_instantane(self):
        st = S.parse_pdv(lire("instantane.xml"))
        self.assertEqual(len(st), 23)
        s = st["49000002"]
        self.assertEqual(s["cp"], "49000")
        self.assertEqual(s["ville"], "ANGERS")
        self.assertAlmostEqual(s["lat"], 47.4676, places=4)
        self.assertAlmostEqual(s["lon"], -0.59379, places=4)
        v, maj = s["prix"]["gazole"]
        self.assertEqual(v, 1.999)
        self.assertEqual(maj, datetime(2026, 11, 28, 15, 2))
        # Encodage ISO-8859-1 bien lu
        villes = {x["ville"] for x in st.values()}
        self.assertTrue(any("é" in v or "É" in v for v in villes) or "PARIS" in villes)

    def test_journee_et_ruptures(self):
        st = S.parse_pdv(lire("jour-20261129.xml"))
        self.assertEqual(len(st), 23)
        n = sum(len(s["ruptures"]) for s in st.values())
        self.assertGreater(n, 0)
        typ, debut = next(r for s in st.values() for r in s["ruptures"].values())
        self.assertIn(typ, ("temporaire", "definitive"))

    def test_ruptures_api(self):
        rs = S.parse_ruptures_api(lire("ruptures-api.json"))
        self.assertTrue(rs)
        for carbs in rs.values():
            for k, (typ, debut) in carbs.items():
                self.assertIn(k, S.ORDRE)
                self.assertIsInstance(debut, datetime)

    def test_prix_aberrants_et_milliemes(self):
        xml = (
            '<?xml version="1.0" encoding="ISO-8859-1"?><pdv_liste>'
            '<pdv id="1" latitude="4800000" longitude="200000" cp="75001" pop="R"><adresse>x</adresse><ville>Paris</ville>'
            '<prix nom="Gazole" id="1" maj="2026-11-30 08:00:00" valeur="0.001"/>'
            '<prix nom="E10" id="5" maj="2026-11-30T08:00:00" valeur="1899"/>'
            '<prix nom="SP98" id="6" maj="" valeur="1.9"/>'
            "</pdv></pdv_liste>"
        ).encode("latin-1")
        st = S.parse_pdv(xml)["1"]
        self.assertNotIn("gazole", st["prix"])
        self.assertEqual(st["prix"]["e10"][0], 1.899)
        self.assertNotIn("sp98", st["prix"])


class TestCommunes(unittest.TestCase):
    def test_normaliser(self):
        self.assertEqual(CM.normaliser("Bourg-en-Bresse"), "BOURG EN BRESSE")
        self.assertEqual(CM.normaliser("BOURG EN BRESSE CEDEX 2"), "BOURG EN BRESSE")
        self.assertEqual(CM.normaliser("ST-DENIS-LÈS-BOURG"), "SAINT DENIS LES BOURG")
        self.assertEqual(CM.normaliser("Ste Foy"), "SAINTE FOY")
        self.assertEqual(CM.normaliser("L'Haÿ-les-Roses"), "L HAY LES ROSES")

    def test_slug(self):
        self.assertEqual(CM.slugifier("Côtes-d'Armor"), "cotes-d-armor")
        self.assertEqual(CM.slugifier("Saint-Étienne"), "saint-etienne")
        self.assertEqual(CM.slugifier("Œuilly"), "oeuilly")

    def test_table_de_correspondance(self):
        """Les stations de l'échantillon tombent dans la même commune que la table du dépôt."""
        ref = CM.Referentiel.depuis_geo_api(json.loads(lire("communes-geo.json")))
        st = S.parse_pdv(lire("instantane.xml"))
        with open(os.path.join(FIX, "attendu-stations-communes.csv"), newline="") as f:
            attendu = {r["station"]: r["insee"] for r in csv.DictReader(f)}
        for sid, s in st.items():
            code, methode = ref.resoudre(s["cp"], s["ville"], s["lat"], s["lon"])
            self.assertEqual(code, attendu[sid], "%s %s %s (%s)" % (sid, s["cp"], s["ville"], methode))
        # Paris : tous les arrondissements vont dans la commune 75056.
        self.assertEqual(ref.resoudre("75015", "PARIS 15", 48.84, 2.29)[0], "75056")

    def test_table_du_depot_coherente(self):
        racine = os.path.dirname(os.path.dirname(__file__))
        table = CM.lire_table(os.path.join(racine, "data", "stations-communes.csv"))
        communes = CM.lire_communes_csv(os.path.join(racine, "data", "communes.csv"))
        self.assertGreater(len(table), 9000)
        manquantes = [s for s, (ins, m) in table.items() if m != "introuvable" and ins not in communes]
        self.assertEqual(manquantes, [])

    def test_anciennes_communes(self):
        communes = {
            "45191": {"nom": "Le Malesherbois", "dep": "45", "cps": ["45330"], "lat": 48.29, "lon": 2.41, "pop": 8000},
            "45013": {"nom": "Augerville-la-Rivière", "dep": "45", "cps": ["45330"], "lat": 48.25, "lon": 2.43, "pop": 250},
        }
        ref = CM.Referentiel(communes, [{"nom": "Malesherbes", "chefLieu": "45191"}])
        self.assertEqual(ref.resoudre("45330", "MALESHERBES", 48.26, 2.43), ("45191", "cp+ancienne"))


class TestHistorique(unittest.TestCase):
    def test_compact_et_moyennes(self):
        st = S.parse_pdv(lire("jour-20261129.xml"))
        comp = H.compacter(st)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "j.json")
            with open(p, "w") as f:
                json.dump(comp, f)
            prix, metas = H.lire_jour_compact(p)
        self.assertEqual(set(metas), set(st))
        frais = H.prix_frais_du_jour(prix, date(2026, 11, 29))
        dep = {sid: "49" if s["cp"].startswith("49") else "75" for sid, s in st.items()}
        moy = H.moyennes(frais, dep, min_dep=1)
        self.assertIn("49", moy)
        self.assertTrue(1.5 < moy["49"]["gazole"] < 2.6)

    def test_ecriture_idempotente(self):
        hist = {"2026-11-29": {"FR": {"gazole": 2.0419}, "49": {"gazole": 2.01, "e10": 1.9}}}
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(len(H.ecrire_historique(d, hist, {"2026-11"})), 1)
            self.assertEqual(H.ecrire_historique(d, hist, {"2026-11"}), [])
            relu = H.lire_historique(d)
        self.assertEqual(relu, hist)


class TestRegles(unittest.TestCase):
    def station(self, **kw):
        s = {"id": "1", "cp": "49000", "ville": "Angers", "adresse": "1 rue", "lat": 47.47, "lon": -0.55,
             "autoroute": False, "prix": {}, "ruptures": {}, "fermee": False}
        s.update(kw)
        return s

    def test_fraicheur(self):
        now = datetime(2026, 11, 30, 12, 0)
        s = self.station(prix={"gazole": (1.9, datetime(2026, 11, 22, 8, 0)), "e10": (1.8, datetime(2026, 11, 29, 8, 0))})
        self.assertEqual(M.statut(s, "gazole", now)[0], "ancien")
        self.assertEqual(M.statut(s, "e10", now)[0], "frais")

    def test_rupture(self):
        now = datetime(2026, 11, 30, 12, 0)
        s = self.station(
            prix={"gazole": (1.9, datetime(2026, 11, 29, 8, 0)), "e10": (1.8, datetime(2026, 11, 29, 8, 0))},
            ruptures={"gazole": ("temporaire", datetime(2026, 11, 29, 9, 0)),
                      "e10": ("temporaire", datetime(2026, 11, 1, 9, 0)),
                      "e85": ("definitive", datetime(2020, 1, 1))},
        )
        self.assertEqual(M.statut(s, "gazole", now)[0], "rupture")
        self.assertEqual(M.statut(s, "e10", now)[0], "frais")  # prix déclaré après la rupture
        self.assertIsNone(M.statut(s, "e85", now))

    def test_prix_ancien_hors_moyenne(self):
        now = datetime(2026, 11, 30, 12, 0)
        stations = {
            "1": self.station(id="1", prix={"gazole": (1.9, datetime(2026, 11, 29))}),
            "2": self.station(id="2", prix={"gazole": (2.0, datetime(2026, 11, 30))}),
            "3": self.station(id="3", prix={"gazole": (1.5, datetime(2026, 10, 1))}),
        }
        table = {k: ("49007", "cp") for k in stations}
        communes = {"49007": {"nom": "Angers", "dep": "49", "cps": ["49000"], "lat": 47.47, "lon": -0.55, "pop": 1}}
        deps = {"49": {"nom": "Maine-et-Loire", "slug": "maine-et-loire"}}
        m = M.construire(stations, table, communes, deps, now)
        c = m["communes"]["49007"]
        self.assertAlmostEqual(c["moy"]["gazole"][0], 1.95)
        self.assertEqual(c["mini"]["gazole"][0]["id"], "1")
        self.assertTrue(c["page"] is False)  # département sous le seuil de 5 stations

    def test_seuil_commune(self):
        now = datetime(2026, 11, 30, 12, 0)
        stations = {str(i): self.station(id=str(i), prix={"gazole": (1.9, datetime(2026, 11, 29))}) for i in range(6)}
        table = {k: ("49007", "cp") for k in stations}
        table["5"] = ("49353", "cp")
        communes = {
            "49007": {"nom": "Angers", "dep": "49", "cps": ["49000"], "lat": 47.47, "lon": -0.55, "pop": 1},
            "49353": {"nom": "Trélazé", "dep": "49", "cps": ["49800"], "lat": 47.45, "lon": -0.47, "pop": 1},
        }
        deps = {"49": {"nom": "Maine-et-Loire", "slug": "maine-et-loire"}}
        m = M.construire(stations, table, communes, deps, now)
        self.assertTrue(m["communes"]["49007"]["page"])
        self.assertFalse(m["communes"]["49353"]["page"])


class TestTexte(unittest.TestCase):
    def test_prepositions(self):
        self.assertEqual(T.a_ville("Le Mans"), "au Mans")
        self.assertEqual(T.a_ville("Les Ulis"), "aux Ulis")
        self.assertEqual(T.a_ville("La Rochelle"), "à La Rochelle")
        self.assertEqual(T.de_ville("Angers"), "d'Angers")
        self.assertEqual(T.de_ville("Le Mans"), "du Mans")
        self.assertEqual(T.de_ville("Paris"), "de Paris")

    def test_nombres(self):
        self.assertEqual(T.euro(1.923), "1,923 €")
        self.assertEqual(T.centimes(0.021), "2,1 centimes")
        self.assertEqual(T.centimes(0.01), "1 centime")
        self.assertEqual(T.ecart_euro(-0.004), "−0,004 €")
        self.assertEqual(T.nombre(8463), "8 463")

    def test_adresse(self):
        self.assertEqual(T.adresse_propre("596 AVENUE DE TREVOUX"), "596 Avenue de Trevoux")
        self.assertEqual(T.adresse_propre("RN 94"), "RN 94")
        self.assertEqual(T.adresse_propre("16 Avenue de Marboz"), "16 Avenue de Marboz")


if __name__ == "__main__":
    unittest.main()
