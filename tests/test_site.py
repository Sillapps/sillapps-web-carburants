"""Site généré : pages non vides, source sur chaque page, pas de tiret long, sitemap valide.

Un mini-site est construit à partir de l'échantillon réel de tests/fixtures/.
Si _site/ existe (après `python3 build.py`), les mêmes règles sont vérifiées
sur le site complet.
"""

import glob
import json
import os
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

import build
from carburants import communes as CM
from carburants import historique as H
from carburants import modele as M
from carburants import rendu as R
from carburants import sources as S

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(RACINE, "tests", "fixtures")
SITE_COMPLET = os.path.join(RACINE, "_site")
TIRETS = re.compile("[\u2014\u2013]")
SM = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
AD_SCRIPT = "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-9295141541441834"


def lire(nom):
    with open(os.path.join(FIX, nom), "rb") as f:
        return f.read()


def construire_mini(sortie):
    now = datetime(2026, 11, 30, 12, 0)
    stations = S.parse_pdv(lire("instantane.xml"))
    for sid, r in S.parse_ruptures_api(lire("ruptures-api.json")).items():
        if sid in stations:
            stations[sid]["ruptures"] = r
    ref = CM.Referentiel.depuis_geo_api(json.loads(lire("communes-geo.json")))
    table, communes = {}, {}
    CM.rattacher(stations, table, communes, {}, lambda: ref)
    station_dep = {sid: communes[ins]["dep"] for sid, (ins, _m) in table.items()}
    jour = S.parse_pdv(lire("jour-20261129.xml"))
    j = date(2026, 11, 29)
    prix = {sid: dict(s["prix"]) for sid, s in jour.items()}
    hist = {j.isoformat(): H.moyennes(H.prix_frais_du_jour(prix, j), station_dep, min_dep=1)}
    jours_30 = [now.date() - timedelta(days=29 - i) for i in range(30)]
    data_maj = max(maj for s in stations.values() for (_v, maj) in s["prix"].values())
    deps = build.lire_departements()
    return build.generer_site(sortie, stations, table, communes, deps, hist, {}, jours_30, data_maj, now)


class ReglesPages:
    """Règles communes, appliquées au mini-site et au site complet."""

    sortie = None

    def pages(self):
        return sorted(glob.glob(os.path.join(self.sortie, "**", "*.html"), recursive=True))

    def test_pas_de_tirets_longs(self):
        for p in self.pages():
            with open(p, encoding="utf-8") as f:
                html = f.read()
            m = TIRETS.search(html)
            self.assertIsNone(m, "tiret cadratin ou demi-cadratin dans %s : %r" % (
                p, html[max(0, m.start() - 40):m.end() + 40] if m else ""))

    def test_source_sur_chaque_page(self):
        for p in self.pages():
            with open(p, encoding="utf-8") as f:
                html = f.read()
            self.assertIn('href="https://www.prix-carburants.gouv.fr/rubrique/opendata/">prix-carburants.gouv.fr</a>', html, p)
            self.assertIn("ministère de l'Économie, DGCCRF", html, p)
            self.assertIn(">Licence Ouverte v2.0</a>", html, p)
            self.assertRegex(html, r"Données mises à jour le \d\d/\d\d/\d{4} à \d+\u00a0h\u00a0\d\d", p)
            self.assertIn("Site indépendant, non officiel.", html, p)
            self.assertIn('<a href="/a-propos/">À propos</a>', html, p)
            self.assertIn('<a href="/pourquoi-les-prix-varient/">Pourquoi les prix varient</a>', html, p)
            self.assertIn("Un site Sillapps", html, p)

    def test_poids_et_dependances(self):
        for p in self.pages():
            self.assertLess(os.path.getsize(p), 80 * 1024, p)
            with open(p, encoding="utf-8") as f:
                html = f.read()
            # Seul domaine tiers autorisé : le script AdSense, une fois dans le <head>.
            scripts = re.findall(r"<script[^>]+src=\"([^\"]+)\"", html)
            self.assertEqual(scripts, [AD_SCRIPT], p)
            self.assertLess(html.index(AD_SCRIPT), html.index("</head>"), p)
            externes = re.findall(r'<(?:script|link|img|iframe)[^>]+(?:src|href)="(https?://[^"]+)"', html)
            for u in externes:
                if not u.startswith(R.BASE + "/"):  # l'URL canonique est la nôtre
                    self.assertTrue(u.startswith("https://pagead2.googlesyndication.com/"), "%s : %s" % (p, u))
            self.assertNotRegex(html, r'<link[^>]+rel="stylesheet"[^>]+href="https?:', p)
            slots = html.count('class="ad-slot"')
            self.assertLessEqual(slots, 2, p)
            self.assertEqual(html.count('<ins class="adsbygoogle"'), slots, p)
            self.assertEqual(html.count('<p class="pub-mention">Publicité</p>'), slots, p)
            # Lien « Gérer les cookies » accessible au clavier (vrai bouton) qui rouvre le message de Google.
            self.assertIn('<button type="button" class="lien-bouton" onclick="window.googlefc = window.googlefc || {}; '
                          'googlefc.callbackQueue = googlefc.callbackQueue || []; '
                          'googlefc.callbackQueue.push(googlefc.showRevocationMessage);">Gérer les cookies</button>',
                          html, p)
            self.assertIn("<title>", html)
            self.assertEqual(html.count("<h1>"), 1, p)
        self.assertLess(os.path.getsize(os.path.join(self.sortie, "style.css")), 20 * 1024)

    def test_sitemap(self):
        arbre = ET.parse(os.path.join(self.sortie, "sitemap.xml"))
        urls = arbre.getroot().findall(SM + "url")
        self.assertGreater(len(urls), 3)
        for u in urls:
            loc = u.find(SM + "loc").text
            lastmod = u.find(SM + "lastmod").text
            self.assertTrue(loc.startswith(R.BASE + "/"), loc)
            self.assertRegex(lastmod, r"^\d{4}-\d\d-\d\d(T\d\d:\d\d:\d\d[+-]\d\d:\d\d)?$")
            chemin = loc[len(R.BASE):]
            fichier = os.path.join(self.sortie, chemin.lstrip("/"), "index.html")
            self.assertTrue(os.path.exists(fichier), fichier)
            self.assertRegex(chemin, r"^/([a-z0-9-]+/){0,2}$")
        # Pages fixes, et pages de commune en noindex hors du sitemap (mais en ligne).
        locs = {u.find(SM + "loc").text[len(R.BASE):] for u in urls}
        for chemin in ("/", "/methode/", "/pourquoi-les-prix-varient/", "/a-propos/"):
            self.assertIn(chemin, locs)
        for p in self.pages():
            rel = "/" + os.path.relpath(os.path.dirname(p), self.sortie).replace(os.sep, "/") + "/"
            if rel.endswith("/./"):
                continue
            with open(p, encoding="utf-8") as f:
                noindex = '<meta name="robots" content="noindex' in f.read()
            if os.path.basename(p) == "index.html":
                self.assertEqual(rel in locs, not noindex, rel)
        with open(os.path.join(self.sortie, "robots.txt")) as f:
            self.assertIn("Sitemap: %s/sitemap.xml" % R.BASE, f.read())
        with open(os.path.join(self.sortie, "ads.txt")) as f:
            self.assertEqual(f.read(), "google.com, pub-9295141541441834, DIRECT, f08c47fec0942fa0\n")
        with open(os.path.join(self.sortie, "CNAME")) as f:
            self.assertEqual(f.read().strip(), "carburants.sillapps.com")
        self.assertTrue(os.path.exists(os.path.join(self.sortie, "404.html")))

    def test_pages_communes_pleines(self):
        """Chaque page de commune montre au moins SEUIL_COMMUNE stations et un prix en titre."""
        for p in self.pages():
            rel = os.path.relpath(p, self.sortie).split(os.sep)
            if len(rel) != 3:
                continue
            with open(p, encoding="utf-8") as f:
                html = f.read()
            n = html.count('<th scope="row">', html.index('class="stations"'))
            self.assertGreaterEqual(n, M.SEUIL_COMMUNE, p)
            titre = re.search(r"<title>(.*?)</title>", html).group(1)
            self.assertRegex(titre, r"^Prix (gasoil|essence|carburant) .+ aujourd'hui", p)
            self.assertRegex(titre, r"\d,\d{3}\u00a0€", p)
            desc = re.search(r'<meta name="description" content="(.*?)">', html).group(1)
            self.assertRegex(desc, r"\d,\d{3}\u00a0€", p)


class TestMiniSite(ReglesPages, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.sortie = os.path.join(cls.tmp.name, "_site")
        cls.res = construire_mini(cls.sortie)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_pages_attendues(self):
        m = self.res["m"]
        self.assertTrue(os.path.exists(os.path.join(self.sortie, "maine-et-loire", "angers", "index.html")))
        self.assertTrue(os.path.exists(os.path.join(self.sortie, "paris", "paris", "index.html")))
        # Une seule station dans les Hauts-de-Seine : ni page de département ni page de commune.
        self.assertFalse(m["deps"]["92"]["page"])
        self.assertFalse(os.path.exists(os.path.join(self.sortie, "hauts-de-seine")))
        # Aucun département sans station n'a de page.
        for code, d in m["deps"].items():
            self.assertEqual(os.path.exists(os.path.join(self.sortie, d["slug"])), d["page"], code)

    def test_pubs_actives(self):
        self.assertTrue(R.ADS_ENABLED)
        with open(os.path.join(self.sortie, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn('<body class="pubs">', html)
        self.assertEqual(html.count("adsbygoogle.js"), 1)
        self.assertIn('data-ad-slot="9361932696"', html)
        with open(os.path.join(self.sortie, "confidentialite", "index.html"), encoding="utf-8") as f:
            conf = f.read()
        self.assertIn("Google AdSense", conf)
        self.assertIn("https://policies.google.com/technologies/partner-sites", conf)
        self.assertIn("Gérer les cookies", conf)
        self.assertNotIn("aucun cookie", conf.lower())

    def test_titre_commune(self):
        with open(os.path.join(self.sortie, "maine-et-loire", "angers", "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertRegex(html, r"<title>Prix gasoil Angers aujourd'hui : dès \d,\d{3}\u00a0€ \(\d+ stations\)</title>")
        self.assertIn("<h1>Prix carburant Angers aujourd'hui</h1>", html)
        self.assertIn("Station essence pas cher à Angers", html)


@unittest.skipUnless(os.path.exists(os.path.join(SITE_COMPLET, "sitemap.xml")), "lancer build.py d'abord")
class TestSiteComplet(ReglesPages, unittest.TestCase):
    sortie = SITE_COMPLET


if __name__ == "__main__":
    unittest.main()
