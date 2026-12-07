"""Pages HTML du site."""

import json
from datetime import timedelta
from html import escape

from . import texte as T
from .graphique import courbe
from .historique import FRAICHEUR_JOURS
from .modele import SEUIL_COMMUNE, TOP_DEP
from .sources import NOMS, ORDRE

BASE = "https://carburants.sillapps.com"
SITE = "Prix carburants"

# Publicité Google AdSense (active depuis le 30/11/2026). Seul endroit à changer.
# Le consentement RGPD est le message certifié de Google, configuré dans AdSense
# et chargé par le même script. ads.txt est dans static/.
ADS_ENABLED = True
ADS_CLIENT = "ca-pub-9295141541441834"
ADS_SLOT = "9361932696"
ADS_HEAD = (
    '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=%s" '
    'crossorigin="anonymous"></script>' % ADS_CLIENT
)
ADS_BLOC = (
    '<ins class="adsbygoogle" style="display:block" data-ad-client="%s" data-ad-slot="%s" '
    'data-ad-format="auto" data-full-width-responsive="true"></ins>'
    "<script>(adsbygoogle = window.adsbygoogle || []).push({});</script>" % (ADS_CLIENT, ADS_SLOT)
)
# Rouvre le message de consentement de Google (lien « Gérer les cookies » du pied de page).
GERER_COOKIES_JS = (
    "window.googlefc = window.googlefc || {}; googlefc.callbackQueue = googlefc.callbackQueue || []; "
    "googlefc.callbackQueue.push(googlefc.showRevocationMessage);"
)

URL_SOURCE = "https://www.prix-carburants.gouv.fr/rubrique/opendata/"
URL_LICENCE = "https://www.etalab.gouv.fr/licence-ouverte-open-licence/"

# Pictogrammes européens des carburants (norme EN 16942), tels qu'affichés sur les pompes.
ID_EU = {
    "gazole": ("B7", "carre"),
    "e10": ("E10", "rond"),
    "sp98": ("E5", "rond"),
    "sp95": ("E5", "rond"),
    "e85": ("E85", "rond"),
    "gplc": ("LPG", "losange"),
}
COURT = {"gazole": "Gazole", "e10": "E10", "sp98": "SP98", "sp95": "SP95", "e85": "E85", "gplc": "GPLc"}

def e(s):
    """Échappe le texte. Les apostrophes restent lisibles (les attributs sont entre guillemets doubles)."""
    return escape(s, quote=False).replace('"', "&quot;")


def a(href, txt, cls=None):
    return '<a href="%s"%s>%s</a>' % (e(href), ' class="%s"' % cls if cls else "", txt)


def carb_label(k, court=False):
    code, forme = ID_EU[k]
    return '<span class="eu eu-%s" aria-hidden="true">%s</span>%s' % (forme, code, e(COURT[k] if court else NOMS[k]))


def ad_slot(nom):
    contenu = '<p class="pub-mention">Publicité</p>%s' % ADS_BLOC if ADS_ENABLED else ""
    return '<div class="ad-slot" data-slot="%s">%s</div>' % (nom, contenu)


def iso(dt):
    """Heure de Paris avec décalage (hiver +01:00, été +02:00)."""
    off = dt.utcoffset() if dt.tzinfo else None
    if off is None:
        return dt.strftime("%Y-%m-%dT%H:%M:%S")
    return dt.isoformat(timespec="seconds")


def maj_ligne(ctx):
    d = ctx["data_maj"]
    return "Données mises à jour le %s à %s" % (d.strftime("%d/%m/%Y"), T.heure(d))


def pied(ctx):
    return (
        '<footer class="pied"><div class="cadre">'
        "<p><strong>Site indépendant, non officiel.</strong> Les prix sont ceux déclarés par les stations.</p>"
        '<p class="source">Source : %s (ministère de l\'Économie, DGCCRF), %s. %s.</p>'
        '<ul class="liens-pied">'
        "<li>%s</li><li>%s</li><li>%s</li>%s<li>%s</li><li>%s</li>"
        "</ul></div></footer>"
    ) % (
        a(URL_SOURCE, "prix-carburants.gouv.fr"),
        a(URL_LICENCE, "Licence Ouverte v2.0"),
        maj_ligne(ctx),
        a("/methode/", "Méthode"),
        a("/mentions-legales/", "Mentions légales"),
        a("/confidentialite/", "Confidentialité"),
        ('<li><button type="button" class="lien-bouton" onclick="%s">Gérer les cookies</button></li>'
         % GERER_COOKIES_JS) if ADS_ENABLED else "",
        a("mailto:contact@sillapps.com", "contact@sillapps.com"),
        a("https://sillapps.com/", "Un site Sillapps"),
    )


def fil(items):
    """items : [(libellé, chemin)] ; le dernier est la page courante."""
    parts = []
    for i, (lib, chemin) in enumerate(items):
        if i == len(items) - 1:
            parts.append('<li aria-current="page">%s</li>' % e(lib))
        else:
            parts.append("<li>%s</li>" % a(chemin, e(lib)))
    return '<nav class="fil" aria-label="Fil d\'Ariane"><ol>%s</ol></nav>' % "".join(parts)


def jsonld_fil(items):
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": lib, "item": BASE + chemin}
            for i, (lib, chemin) in enumerate(items)
        ],
    }


def jsonld_dataset(nom, description, chemin, lieu, ctx, debut=None):
    d = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": nom,
        "description": description,
        "url": BASE + chemin,
        "dateModified": iso(ctx["data_maj_tz"]),
        "license": URL_LICENCE,
        "isAccessibleForFree": True,
        "isBasedOn": URL_SOURCE,
        "creator": {"@type": "Organization", "name": "Sillapps", "url": "https://sillapps.com/"},
        "spatialCoverage": {"@type": "Place", "name": lieu},
        "variableMeasured": "Prix du litre de carburant en euros",
    }
    if debut:
        d["temporalCoverage"] = "%s/%s" % (debut.isoformat(), ctx["now"].date().isoformat())
    return d


def page(ctx, titre, description, chemin, corps, jsonld=(), robots=None):
    ld = "".join(
        '<script type="application/ld+json">%s</script>'
        % json.dumps(j, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        for j in jsonld
    )
    head_ads = ADS_HEAD if ADS_ENABLED else ""
    return (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>%(t)s</title>"
        '<meta name="description" content="%(d)s">'
        '%(robots)s<link rel="canonical" href="%(u)s">'
        '<meta property="og:type" content="website"><meta property="og:locale" content="fr_FR">'
        '<meta property="og:site_name" content="%(site)s"><meta property="og:title" content="%(t)s">'
        '<meta property="og:description" content="%(d)s"><meta property="og:url" content="%(u)s">'
        '<link rel="preload" href="/fonts/barlowsc-700.woff2" as="font" type="font/woff2" crossorigin>'
        '<link rel="stylesheet" href="/style.css?v=%(v)s">'
        '<link rel="icon" href="/favicon.svg" type="image/svg+xml">'
        '<meta name="theme-color" content="#16181b">'
        "%(ld)s%(ads)s</head><body%(adcls)s>"
        '<header class="haut"><div class="cadre">'
        '<a class="marque" href="/">Prix carburants <span>France</span></a>'
        "</div></header>"
        '<main class="cadre">%(corps)s</main>%(pied)s</body></html>'
    ) % {
        "t": e(titre),
        "d": e(description),
        "u": BASE + chemin,
        "robots": '<meta name="robots" content="%s">' % robots if robots else "",
        "site": SITE,
        "v": ctx["css_version"],
        "ld": ld,
        "ads": head_ads,
        "adcls": ' class="pubs"' if ADS_ENABLED else "",
        "corps": corps,
        "pied": pied(ctx),
    }


# ---------------------------------------------------------------- cellules

def cellule_prix(st, k, top_ids):
    s = st["statuts"].get(k)
    if s is None:
        return '<td class="vide"><span class="sr">non vendu</span></td>'
    if s[0] == "rupture":
        depuis = " depuis le %s" % T.date_courte(s[2]) if s[2] else ""
        return '<td class="rupture">Rupture<small>%s</small></td>' % depuis
    _etat, v, maj = s
    if s[0] == "ancien":
        return '<td class="ancien" title="Prix de plus de %d jours">%s<span class="sr"> (ancien)</span><small>%s</small></td>' % (
            FRAICHEUR_JOURS, T.prix(v), T.date_courte(maj))
    cls = "frais top" if st["id"] in top_ids else "frais"
    sr = '<span class="sr"> (le moins cher)</span>' if st["id"] in top_ids else ""
    return '<td class="%s">%s%s<small>%s</small></td>' % (cls, T.prix(v), sr, T.date_heure_courte(maj))


def lien_carte(st):
    if st["lat"] and st["lon"]:
        return "https://www.openstreetmap.org/?mlat=%.5f&amp;mlon=%.5f#map=17/%.5f/%.5f" % (
            st["lat"], st["lon"], st["lat"], st["lon"])
    return None


def adresse(st, avec_commune=None):
    txt = e(T.adresse_propre(st["adresse"]) or "Adresse non renseignée")
    if avec_commune:
        txt += '<span class="ville">%s</span>' % avec_commune
    if st["autoroute"]:
        txt += '<span class="aut">autoroute</span>'
    return txt


def carbs_presents(stations):
    return [k for k in ORDRE if any(k in s["statuts"] for s in stations)]


def table_stations(stations, m, avec_commune=False):
    ks = carbs_presents(stations)
    top_ids = {}
    tops = {}
    for k in ks:
        fr = [s for s in stations if s["statuts"].get(k, ("",))[0] == "frais"]
        if fr:
            best = min(s["statuts"][k][1] for s in fr)
            tops[k] = {s["id"] for s in fr if s["statuts"][k][1] == best}
    lignes = []
    for s in stations:
        carte = lien_carte(s)
        com = None
        if avec_commune:
            c = m["communes"][s["insee"]]
            com = e(c["nom"])
        addr = adresse(s, com)
        th = '<th scope="row">%s</th>' % (
            '<a href="%s" rel="nofollow">%s</a>' % (carte, addr) if carte else addr)
        lignes.append("<tr>%s%s</tr>" % (th, "".join(cellule_prix(s, k, tops.get(k, set())) for k in ks)))
    entete = "".join('<th scope="col">%s</th>' % carb_label(k, court=True) for k in ks)
    return (
        '<div class="defile"><table class="stations"><thead><tr><th scope="col">Station (adresse)</th>%s</tr></thead>'
        "<tbody>%s</tbody></table></div>"
    ) % (entete, "".join(lignes))


# ---------------------------------------------------------------- accueil

def accueil(m, ctx):
    nat = m["nat"]
    h = ctx["historique"]
    j7 = (ctx["now"] - timedelta(days=7)).date().isoformat()
    hier = (ctx["now"] - timedelta(days=1)).date().isoformat()
    deps = [d for d in m["deps"].values() if d["page"]]
    nb_st = sum(1 for s in m["stations"] if s["frais"])

    g = nat.get("gazole")
    intro = []
    if g:
        ref = h.get(j7, {}).get("FR", {}).get("gazole")
        phr = "Le gazole coûte %s en moyenne en France ce %s" % (T.euro(g[0]), T.date_longue(ctx["now"], annee=False))
        if ref:
            d = g[0] - ref
            if abs(d) < 0.0005:
                phr += ", comme il y a 7 jours."
            else:
                phr += ", %s qu'il y a 7 jours." % ("%s de %s" % (T.centimes(d), "plus" if d > 0 else "moins"))
        else:
            phr += "."
        intro.append(phr)
    e10 = nat.get("e10")
    if e10:
        intro.append("Le SP95-E10 est à %s." % T.euro(e10[0]))
    intro.append("Moyennes calculées sur %s qui ont déclaré un prix depuis moins de %d jours." % (
        T.pluriel(nb_st, "station"), FRAICHEUR_JOURS))

    lignes = []
    for k in ORDRE:
        if k not in nat:
            continue
        v, n = nat[k]
        vh = h.get(hier, {}).get("FR", {}).get(k)
        v7 = h.get(j7, {}).get("FR", {}).get(k)
        lignes.append(
            "<tr><th scope=\"row\">%s</th><td class=\"gros\">%s</td><td>%s</td><td>%s</td><td class=\"n\">%s</td></tr>" % (
                carb_label(k), T.prix(v), T.ecart_euro(v - vh) if vh else "", T.ecart_euro(v - v7) if v7 else "",
                T.nombre(n))
        )
    tableau_nat = (
        '<div class="panneau"><table class="moyennes"><caption>Prix moyen du litre en France</caption>'
        '<thead><tr><th scope="col">Carburant</th><th scope="col">Moyenne</th><th scope="col">Depuis hier</th>'
        '<th scope="col">En 7 jours</th><th scope="col">Stations</th></tr></thead><tbody>%s</tbody></table></div>'
    ) % "".join(lignes)

    # Courbe nationale 30 jours
    jours, series = serie_zone(ctx, "FR", nat)
    graphe = courbe(
        [("c-gazole", "Gazole", series["gazole"], False), ("c-e10", "SP95-E10", series["e10"], False),
         ("c-sp98", "SP98", series["sp98"], False)],
        jours, "Prix moyens en France sur 30 jours")

    # Départements les moins chers / plus chers (gazole)
    classes = sorted((d for d in deps if "gazole" in d["moy"]), key=lambda d: d["moy"]["gazole"][0])

    def tab_deps(liste, cap):
        rows = "".join(
            "<tr><th scope=\"row\">%s</th><td>%s</td><td>%s</td></tr>" % (
                a(d["chemin"], "%s <span class=\"code\">%s</span>" % (e(d["nom"]), d["code"])),
                T.prix(d["moy"]["gazole"][0]),
                T.prix(d["moy"]["e10"][0]) if "e10" in d["moy"] else "",
            )
            for d in liste
        )
        return (
            '<table class="liste"><caption>%s</caption><thead><tr><th scope="col">Département</th>'
            '<th scope="col">Gazole</th><th scope="col">E10</th></tr></thead><tbody>%s</tbody></table>'
        ) % (cap, rows)

    moins = tab_deps(classes[:10], "Les 10 moins chers")
    plus = tab_deps(list(reversed(classes[-10:])), "Les 10 plus chers")

    tous = "".join(
        "<li>%s<span>%s</span></li>" % (
            a(d["chemin"], "<span class=\"code\">%s</span> %s" % (d["code"], e(d["nom"]))),
            T.prix(d["moy"]["gazole"][0]) if "gazole" in d["moy"] else "",
        )
        for d in sorted(deps, key=lambda d: d["code"])
    )

    corps = (
        "<h1>Prix des carburants en France aujourd'hui</h1>"
        '<p class="maj">%s.</p>'
        '<p class="intro">%s</p>'
        "%s"
        '<form class="recherche" id="recherche" role="search" hidden action="/" onsubmit="return false">'
        '<label for="q">Trouver une commune</label>'
        '<input id="q" type="search" autocomplete="off" placeholder="Ex. : Angers, Le Mans" '
        'aria-describedby="q-aide" aria-controls="q-res">'
        '<p id="q-aide" class="aide">%s ont leur page (au moins %d stations avec un prix récent).</p>'
        '<ul id="q-res" class="resultats"></ul></form>'
        "%s"
        "<h2>Évolution sur 30 jours</h2>%s"
        "<h2>Départements les moins chers et les plus chers</h2>"
        '<p class="note">Classés sur le prix moyen du gazole, en euros par litre.</p>'
        '<div class="deux">%s%s</div>'
        '<h2 id="departements">Tous les départements</h2>'
        '<p class="note">Prix moyen du gazole. Les départements d\'outre-mer ne sont pas dans les données officielles.</p>'
        '<ul class="deps">%s</ul>'
        "%s"
    ) % (
        maj_ligne(ctx), " ".join(intro), tableau_nat,
        T.pluriel(ctx["nb_pages_communes"], "commune"), SEUIL_COMMUNE,
        ad_slot("accueil-haut"), graphe or "<p>Historique pas encore disponible.</p>",
        moins, plus, tous, ad_slot("accueil-bas"),
    ) + SCRIPT_RECHERCHE

    desc = "Prix moyen du litre en France aujourd'hui : %s. Prix datés, stations par commune et département." % ", ".join(
        "%s %s" % (COURT[k], T.euro(nat[k][0])) for k in ("gazole", "e10", "sp98") if k in nat)
    titre = "Prix carburant aujourd'hui en France : gazole %s, E10 %s" % (
        T.euro(nat["gazole"][0], 3) if "gazole" in nat else "", T.euro(nat["e10"][0], 3) if "e10" in nat else "")
    ld = [jsonld_dataset("Prix des carburants en France", desc, "/", "France", ctx, ctx.get("debut_historique"))]
    return page(ctx, titre, desc, "/", corps, ld)


SCRIPT_RECHERCHE = """<script>
(function(){var f=document.getElementById('recherche');if(!f||!window.fetch)return;f.hidden=false;
var q=document.getElementById('q'),r=document.getElementById('q-res'),data=null;
function n(s){return s.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();}
function load(){if(data)return Promise.resolve(data);return fetch('/communes.json').then(function(x){return x.json();}).then(function(d){data=d.map(function(c){return [c[0],c[1],c[2],n(c[0])];});return data;});}
function show(){var v=n(q.value);if(v.length<2){r.innerHTML='';return;}load().then(function(d){var a=[],b=[];
d.forEach(function(c){if(c[3].indexOf(v)===0)a.push(c);else if(c[3].indexOf(v)>0)b.push(c);});
var l=a.concat(b).slice(0,8);r.innerHTML=l.length?l.map(function(c){return '<li><a href="'+c[1]+'">'+c[0].replace(/</g,'')+' <span>('+c[2]+')</span></a></li>';}).join(''):'<li class="rien">Pas de page pour cette commune. Cherchez son département plus bas.</li>';});}
q.addEventListener('focus',load);q.addEventListener('input',show);})();
</script>"""


def serie_zone(ctx, zone, moy_live):
    """30 derniers jours (historique du dépôt) + aujourd'hui (flux instantané)."""
    h = ctx["historique"]
    jours = ctx["jours_30"]
    series = {k: [] for k in ORDRE}
    for j in jours[:-1]:
        vals = h.get(j.isoformat(), {}).get(zone, {})
        for k in ORDRE:
            series[k].append(vals.get(k))
    for k in ORDRE:
        series[k].append(moy_live[k][0] if k in moy_live else None)
    return jours, series


# ---------------------------------------------------------------- département

def page_departement(m, d, ctx):
    nat = m["nat"]
    h = ctx["historique"]
    hier = (ctx["now"] - timedelta(days=1)).date().isoformat()
    vh = h.get(hier, {}).get(d["code"], {})
    deps = [x for x in m["deps"].values() if x["page"]]
    nom_code = "%s (%s)" % (d["nom"], d["code"])

    intro = ["%s dans le département, dont %s avec un prix de moins de %d jours." % (
        T.pluriel(len(d["stations"]), "station"), T.nombre(d["nb_frais"]), FRAICHEUR_JOURS)]
    for k in ("gazole", "e10"):
        if k not in d["moy"]:
            continue
        v = d["moy"][k][0]
        phr = "Le %s coûte %s en moyenne" % ("gazole" if k == "gazole" else "SP95-E10", T.euro(v))
        if k in nat:
            phr += ", %s" % T.phrase_ecart(v - nat[k][0], "la moyenne nationale")
        rang = sorted(x["moy"][k][0] for x in deps if k in x["moy"])
        if v in rang:
            pos = rang.index(v) + 1
            phr += " (%s sur %d)" % ("le moins cher" if pos == 1 else "%de moins cher" % pos, len(rang))
        intro.append(phr + ".")

    lignes = []
    for k in ORDRE:
        if k not in d["moy"]:
            continue
        v, n = d["moy"][k]
        mini = d["mini"][k][0]
        lignes.append(
            "<tr><th scope=\"row\">%s</th><td class=\"gros\">%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                carb_label(k), T.prix(v),
                T.ecart_euro(v - nat[k][0]) if k in nat else "",
                T.ecart_euro(v - vh[k]) if k in vh else "",
                T.prix(mini["statuts"][k][1]),
            )
        )
    tableau = (
        '<div class="panneau"><table class="moyennes"><caption>Prix moyen du litre, %s</caption>'
        '<thead><tr><th scope="col">Carburant</th><th scope="col">Moyenne</th><th scope="col">Écart France</th>'
        '<th scope="col">Depuis hier</th><th scope="col">Le moins cher</th></tr></thead><tbody>%s</tbody></table></div>'
    ) % (e(nom_code), "".join(lignes))

    # 10 moins chères par carburant
    blocs = []
    for k in ORDRE:
        liste = d["mini"].get(k, [])[:TOP_DEP]
        if not liste:
            continue
        rows = []
        for i, s in enumerate(liste):
            c = m["communes"][s["insee"]]
            com = a(c["chemin"], e(c["nom"])) if c["page"] else e(c["nom"])
            v, maj = s["statuts"][k][1], s["statuts"][k][2]
            rows.append(
                "<tr><td class=\"rang\">%d</td><td class=\"prix\">%s</td><td>%s<span class=\"ville\">%s</span>%s</td>"
                "<td class=\"date\">%s</td></tr>" % (
                    i + 1, T.prix(v), e(T.adresse_propre(s["adresse"])), com,
                    '<span class="aut">autoroute</span>' if s["autoroute"] else "", T.date_heure_courte(maj))
            )
        blocs.append(
            '<section class="top"><h3>%s</h3><table class="classement"><thead><tr><th scope="col">#</th>'
            '<th scope="col">Prix</th><th scope="col">Adresse</th><th scope="col">Mis à jour</th></tr></thead>'
            "<tbody>%s</tbody></table></section>" % (carb_label(k), "".join(rows))
        )

    jours, series = serie_zone(ctx, d["code"], d["moy"])
    _j, sfr = serie_zone(ctx, "FR", nat)
    graphe = courbe(
        [("c-gazole", "Gazole, %s" % d["nom"], series["gazole"], False),
         ("c-gazole", "Gazole, France", sfr["gazole"], True),
         ("c-e10", "SP95-E10, %s" % d["nom"], series["e10"], False),
         ("c-e10", "SP95-E10, France", sfr["e10"], True)],
        jours, "Prix moyens sur 30 jours, %s et France" % d["nom"])

    # Communes
    rows = []
    for insee in d["communes"]:
        c = m["communes"][insee]
        g = c["mini"].get("gazole")
        e10 = c["mini"].get("e10")
        rows.append("<tr><th scope=\"row\">%s</th><td class=\"n\">%d</td><td>%s</td><td>%s</td></tr>" % (
            a(c["chemin"], e(c["nom"])) if c["page"] else e(c["nom"]),
            len(c["stations"]),
            T.prix(g[0]["statuts"]["gazole"][1]) if g else "",
            T.prix(e10[0]["statuts"]["e10"][1]) if e10 else "",
        ))
    nb_pages = sum(1 for i in d["communes"] if m["communes"][i]["page"])
    communes_html = (
        '<p class="note">%s avec au moins une station. Les %d communes en lien ont leur page (au moins %d stations '
        "avec un prix récent). Prix le plus bas du jour, en euros par litre.</p>"
        '<div class="defile"><table class="liste communes"><thead><tr><th scope="col">Commune</th>'
        '<th scope="col">Stations</th><th scope="col">Gazole</th><th scope="col">E10</th></tr></thead>'
        "<tbody>%s</tbody></table></div>"
    ) % (T.pluriel(len(d["communes"]), "commune"), nb_pages, SEUIL_COMMUNE, "".join(rows))

    voisins = "".join(
        "<li>%s<span>%s</span></li>" % (
            a(m["deps"][c]["chemin"], "%s <span class=\"code\">%s</span>" % (e(m["deps"][c]["nom"]), c)),
            T.prix(m["deps"][c]["moy"]["gazole"][0]) if "gazole" in m["deps"][c]["moy"] else "")
        for c in d.get("voisins", []))

    items = [("Accueil", "/"), (nom_code, d["chemin"])]
    corps = (
        fil(items)
        + "<h1>Prix carburant %s</h1>" % e(nom_code)
        + '<p class="maj">%s.</p>' % maj_ligne(ctx)
        + '<p class="intro">%s</p>' % " ".join(intro)
        + tableau
        + ad_slot("dep-haut")
        + "<h2>Stations les moins chères</h2>"
        + '<p class="note">Les %d prix les plus bas par carburant, parmi les prix de moins de %d jours.</p>' % (
            TOP_DEP, FRAICHEUR_JOURS)
        + '<div class="tops">%s</div>' % "".join(blocs)
        + ("<h2>Évolution sur 30 jours</h2>%s" % graphe if graphe else "")
        + "<h2>Prix par commune</h2>%s" % communes_html
        + ('<h2>Départements voisins</h2><ul class="deps">%s</ul>' % voisins if voisins else "")
        + ad_slot("dep-bas")
    )
    g = d["moy"].get("gazole")
    if g:
        titre = "Prix gazole %s aujourd'hui : %s en moyenne" % (nom_code, T.euro(g[0]))
    else:
        k0 = next(iter(d["moy"]), None)
        titre = "Prix carburant %s aujourd'hui" % nom_code + (
            " : %s %s en moyenne" % (COURT[k0], T.euro(d["moy"][k0][0])) if k0 else "")
    parts = ["%s %s" % (COURT[k], T.euro(d["moy"][k][0])) for k in ("gazole", "e10", "sp98") if k in d["moy"]]
    desc = "Prix moyens %s le %s : %s. Les %d stations les moins chères par carburant, %s." % (
        nom_code, T.date_courte(ctx["now"]), ", ".join(parts), TOP_DEP,
        T.pluriel(len(d["stations"]), "station"))
    ld = [jsonld_dataset("Prix des carburants, %s" % nom_code, desc, d["chemin"], d["nom"], ctx,
                         ctx.get("debut_historique")), jsonld_fil(items)]
    return page(ctx, titre, desc, d["chemin"], corps, ld)


# ---------------------------------------------------------------- commune

def page_commune(m, c, ctx):
    d = m["deps"][c["dep"]]
    nom = c["nom"]
    stations = c["stations"]
    n = len(stations)
    nom_code = "%s (%s)" % (d["nom"], d["code"])

    k_titre = "gazole" if "gazole" in c["mini"] else next((k for k in ORDRE if k in c["mini"]), None)
    intro = []
    phr = "%s %s." % (T.pluriel(n, "station"), T.a_ville(nom))
    intro.append(phr[0].upper() + phr[1:])
    if k_titre:
        best = c["mini"][k_titre][0]
        v, maj = best["statuts"][k_titre][1], best["statuts"][k_titre][2]
        egaux = sum(1 for s in c["mini"][k_titre] if s["statuts"][k_titre][1] == v)
        intro.append("%s le moins cher : %s, %s, prix du %s à %s.%s" % (
            "Gazole" if k_titre == "gazole" else NOMS[k_titre], T.euro(v), e(T.adresse_propre(best["adresse"])),
            T.date_courte(maj), T.heure(maj),
            " %d stations affichent ce prix." % egaux if egaux > 1 else ""))
        moy = c["moy"].get(k_titre)
        if moy and moy[1] >= 2 and k_titre in d["moy"] and len(stations) < len(d["stations"]):
            intro.append("La moyenne %s (%s) est %s." % (
                T.de_ville(nom), T.euro(moy[0]),
                T.phrase_ecart(moy[0] - d["moy"][k_titre][0], "la moyenne du département")))
        fr = c["mini"][k_titre]
        if len(fr) >= 2:
            ecart = fr[-1]["statuts"][k_titre][1] - v
            if ecart >= 0.01:
                intro.append("Entre la station la moins chère et la plus chère, l'écart est de %s par litre, "
                             "soit %s sur un plein de 50 litres." % (
                                 T.centimes(ecart), T.euro(ecart * 50, 2)))

    # Panneau « station pas chère » : par carburant, la moins chère.
    lignes = []
    for k in ORDRE:
        if k not in c["mini"]:
            continue
        s = c["mini"][k][0]
        v, maj = s["statuts"][k][1], s["statuts"][k][2]
        ecart = ""
        if k in d["moy"]:
            ecart = T.ecart_euro(v - d["moy"][k][0])
        lignes.append(
            "<tr><th scope=\"row\">%s</th><td class=\"gros\">%s</td><td class=\"ou\">%s<small>%s</small></td>"
            "<td>%s</td></tr>" % (
                carb_label(k), T.prix(v), e(T.adresse_propre(s["adresse"])), T.date_heure_courte(maj), ecart)
        )
    panneau = (
        '<div class="panneau"><table class="moyennes moins-cher"><caption>Le prix le plus bas par carburant</caption>'
        '<thead><tr><th scope="col">Carburant</th><th scope="col">Prix</th><th scope="col">Où</th>'
        '<th scope="col">Écart moyenne dép.</th></tr></thead><tbody>%s</tbody></table></div>'
    ) % "".join(lignes)

    # Courbe 30 jours : moyenne de la commune et du département.
    jours = ctx["jours_30"]
    sc = ctx["series_communes"].get(c["insee"], {})
    _j, sd = serie_zone(ctx, d["code"], d["moy"])
    series = []
    for k, cls, lib in (("gazole", "c-gazole", "Gazole"), ("e10", "c-e10", "SP95-E10")):
        pts = [sc.get(j.isoformat(), {}).get(k) for j in jours[:-1]]
        pts.append(c["moy"][k][0] if k in c["moy"] else None)
        if sum(1 for p in pts if p is not None) >= 7:
            series.append((cls, "%s, %s" % (lib, nom), pts, False))
            series.append((cls, "%s, moyenne %s" % (lib, d["nom"]), sd[k], True))
    graphe = courbe(series, jours, "Prix moyens sur 30 jours, %s et %s" % (nom, d["nom"])) if series else ""

    # Tableau récapitulatif 30 jours / 7 jours / aujourd'hui
    recap = ""
    if graphe:
        rows = []
        for k in ("gazole", "e10"):
            pts = [sc.get(j.isoformat(), {}).get(k) for j in jours[:-1]]
            if k not in c["moy"]:
                continue
            vals = [p for p in pts if p is not None] + [c["moy"][k][0]]
            il30 = next((p for p in pts if p is not None), None)
            il7 = pts[-7] if len(pts) >= 7 else None
            rows.append("<tr><th scope=\"row\">%s</th><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                COURT[k], T.prix(il30) if il30 else "", T.prix(il7) if il7 else "",
                T.prix(c["moy"][k][0]), T.prix(min(vals)), T.prix(max(vals))))
        if rows:
            recap = (
                '<div class="defile"><table class="liste recap"><caption>Moyenne %s, en euros par litre</caption>'
                '<thead><tr><th scope="col">Carburant</th><th scope="col">Il y a 30 j</th><th scope="col">Il y a 7 j</th>'
                '<th scope="col">Aujourd\'hui</th><th scope="col">Plus bas</th><th scope="col">Plus haut</th></tr></thead>'
                "<tbody>%s</tbody></table></div>"
            ) % (T.de_ville(nom), "".join(rows))

    vois = []
    for dist, insee in c.get("voisines", []):
        o = m["communes"][insee]
        g = o["mini"].get("gazole")
        vois.append("<li>%s<span>%s</span></li>" % (
            a(o["chemin"], "%s <span class=\"code\">%s km</span>" % (e(o["nom"]), int(round(dist)))),
            ("gazole dès %s" % T.prix(g[0]["statuts"]["gazole"][1])) if g else ""))
    voisines = (
        '<h2>Communes voisines</h2><ul class="deps voisines">%s</ul>' % "".join(vois) if vois else "")

    items = [("Accueil", "/"), (nom_code, d["chemin"]), (nom, c["chemin"])]
    ks = carbs_presents(stations)
    corps = (
        fil(items)
        + "<h1>Prix carburant %s aujourd'hui</h1>" % e(nom)
        + '<p class="maj">%s.</p>' % maj_ligne(ctx)
        + '<p class="intro">%s</p>' % " ".join(intro)
        + "<h2>Station essence pas cher %s</h2>" % e(T.a_ville(nom))
        + panneau
        + ad_slot("commune-haut")
        + "<h2>Toutes les stations %s (%d)</h2>" % (e(T.de_ville(nom)), n)
        + '<p class="note">Prix en euros par litre, avec la date de mise à jour. <span class="ex-top">En vert</span> : '
          'le moins cher. <span class="ex-ancien">En gris</span> : prix de plus de %d jours, hors moyennes. '
          "Touchez une adresse pour la voir sur une carte.</p>" % FRAICHEUR_JOURS
        + table_stations(stations, m)
        + ("<h2>Prix sur 30 jours %s</h2>%s%s" % (e(T.a_ville(nom)), graphe, recap) if graphe else "")
        + voisines
        + '<p class="retour">%s</p>' % a(d["chemin"], "Tous les prix du département %s" % e(nom_code))
        + ad_slot("commune-bas")
    )
    if k_titre:
        best = c["mini"][k_titre][0]["statuts"][k_titre][1]
        if k_titre == "gazole":
            titre = "Prix gasoil %s aujourd'hui : dès %s (%s)" % (nom, T.euro(best), T.pluriel(n, "station"))
        else:
            titre = "Prix essence %s aujourd'hui : %s dès %s (%s)" % (
                nom, COURT[k_titre], T.euro(best), T.pluriel(n, "station"))
    else:
        titre = "Prix carburant %s aujourd'hui" % nom
    parts = ["%s dès %s" % (COURT[k], T.euro(c["mini"][k][0]["statuts"][k][1]))
             for k in ("gazole", "e10", "sp98", "sp95", "e85", "gplc") if k in c["mini"]][:3]
    # Une commune peut n'avoir de prix récent que pour l'E85 ou le GPLc (Quingey, 07/12/2026).
    desc = "%s %s le %s. %s, prix datés et comparés à la moyenne du département." % (
        ", ".join(parts) or "Prix des carburants", T.a_ville(nom), T.date_courte(ctx["now"]),
        T.pluriel(n, "station"))
    desc = desc[0].upper() + desc[1:]
    ld = [jsonld_dataset("Prix des carburants %s" % T.a_ville(nom), desc, c["chemin"], nom, ctx,
                         ctx.get("debut_historique")), jsonld_fil(items)]
    del ks
    return page(ctx, titre, desc, c["chemin"], corps, ld)


# ---------------------------------------------------------------- pages fixes

def page_methode(ctx):
    corps = (
        fil([("Accueil", "/"), ("Méthode", "/methode/")])
        + "<h1>D'où viennent les prix</h1>"
        '<div class="texte">'
        "<p>Chaque station-service en France doit déclarer ses prix sur le site du gouvernement "
        "%s. Le ministère de l'Économie (DGCCRF) les publie en données ouvertes, sous %s. "
        "Ce site relit ces données toutes les deux heures, de 6 h à 22 h (7 h à 23 h en été).</p>"
        "<h2>Prix récents et prix anciens</h2>"
        "<p>Une station peut oublier de mettre son prix à jour. Un prix déclaré il y a plus de %d jours "
        "reste affiché, en gris et avec sa date, mais il ne compte ni dans les moyennes ni dans les "
        "« moins cher ». Le 30/11/2026, les prix du gazole de plus de 7 jours étaient en moyenne 13 centimes "
        "plus hauts que ceux du jour dans le même département.</p>"
        "<h2>Ruptures</h2>"
        "<p>Une station peut signaler qu'un carburant manque. Le tableau affiche alors « Rupture » avec la date "
        "de début, et le prix n'est pas compté.</p>"
        "<h2>Communes et départements</h2>"
        "<p>Les données ne donnent ni le nom ni l'enseigne des stations : une station est désignée par son adresse. "
        "Chaque station est rattachée à une commune avec son code postal, le nom de la ville déclaré et ses "
        "coordonnées, comparés au référentiel des communes de l'INSEE publié par %s (Licence Ouverte). "
        "Une commune a sa page quand au moins %d de ses stations ont un prix de moins de %d jours. "
        "Les autres stations restent visibles sur la page de leur département.</p>"
        "<h2>Moyennes</h2>"
        "<p>La moyenne d'une commune, d'un département ou de la France est la moyenne simple des prix récents "
        "des stations, sans pondération par les volumes vendus. L'historique garde chaque jour la moyenne "
        "de chaque département, calculée sur les prix en fin de journée.</p>"
        "<h2>Erreurs</h2>"
        "<p>Les prix sont ceux déclarés par les stations. Un prix aberrant (moins de 1 € le litre de gazole, "
        "par exemple) est écarté. Une erreur sur une page : écrivez à %s.</p>"
        "</div>"
    ) % (
        a("https://www.prix-carburants.gouv.fr/", "prix-carburants.gouv.fr"),
        a(URL_LICENCE, "Licence Ouverte v2.0"),
        FRAICHEUR_JOURS,
        a("https://geo.api.gouv.fr/", "geo.api.gouv.fr"),
        SEUIL_COMMUNE, FRAICHEUR_JOURS,
        a("mailto:contact@sillapps.com", "contact@sillapps.com"),
    )
    return page(ctx, "D'où viennent les prix des carburants | Prix carburants",
                "Source des prix, règle des prix anciens (plus de %d jours), ruptures, rattachement des stations "
                "aux communes et calcul des moyennes." % FRAICHEUR_JOURS, "/methode/", corps)


def page_legale(ctx):
    corps = (
        fil([("Accueil", "/"), ("Mentions légales", "/mentions-legales/")])
        + "<h1>Mentions légales</h1><div class=\"texte\">"
        "<h2>Éditeur</h2>"
        "<p>Maxime Silla Pellicer, entrepreneur individuel, nom commercial Sillapps.<br>"
        "19 Rue des Causses, 91940 Les Ulis, France.<br>"
        "SIREN 843 074 303. TVA intracommunautaire FR10843074303.<br>"
        "Contact : %s</p>"
        "<p>Directeur de la publication : Maxime Silla Pellicer.</p>"
        "<h2>Hébergeur</h2>"
        "<p>GitHub Inc., 88 Colin P Kelly Jr St, San Francisco, CA 94107, États-Unis (GitHub Pages).</p>"
        "<h2>Données</h2>"
        "<p>Prix des carburants : %s, ministère de l'Économie (DGCCRF), sous %s. "
        "Référentiel des communes : %s (INSEE), sous Licence Ouverte. "
        "Ce site est indépendant. Il n'est ni édité ni validé par l'administration.</p>"
        "<p>Les prix sont ceux déclarés par les stations. Ils peuvent changer à tout moment "
        "et le prix affiché à la pompe fait foi.</p>"
        "</div>"
    ) % (
        a("mailto:contact@sillapps.com", "contact@sillapps.com"),
        a(URL_SOURCE, "prix-carburants.gouv.fr"),
        a(URL_LICENCE, "Licence Ouverte v2.0"),
        a("https://geo.api.gouv.fr/", "geo.api.gouv.fr"),
    )
    return page(ctx, "Mentions légales | Prix carburants", "Éditeur, hébergeur et sources des données du site.",
                "/mentions-legales/", corps)


def page_confidentialite(ctx):
    corps = (
        fil([("Accueil", "/"), ("Confidentialité", "/confidentialite/")])
        + "<h1>Politique de confidentialité</h1><div class=\"texte\">"
        "<p>Mise à jour le 30/11/2026.</p>"
        "<h2>Publicité</h2>"
        "<p>Le site affiche des annonces Google AdSense. Google et ses partenaires peuvent déposer et lire "
        "des cookies ou des identifiants sur votre appareil pour diffuser les annonces et mesurer leurs résultats. "
        "Les annonces ne sont personnalisées que si vous l'acceptez dans le message de Google affiché à "
        "votre première visite.</p>"
        "<p>Base légale : votre consentement (article 6.1.a du RGPD et article 82 de la loi Informatique et "
        "Libertés). Vous pouvez retirer ou changer votre choix à tout moment avec le lien « Gérer les cookies » "
        "en bas de chaque page.</p>"
        "<p>Pour savoir comment Google utilise ces données : %s.</p>"
        "<h2>Ce que le site collecte</h2>"
        "<p>Le site lui-même ne collecte aucune donnée personnelle et n'utilise aucun autre traceur, "
        "ni outil de mesure d'audience. La recherche de commune se fait dans votre navigateur : "
        "ce que vous tapez n'est envoyé nulle part.</p>"
        "<p>L'hébergeur, GitHub Pages (GitHub Inc.), enregistre les adresses IP des visiteurs dans ses journaux "
        "techniques, pour la sécurité du service. Voir la %s.</p>"
        "<p>Les liens « carte » ouvrent OpenStreetMap, un site tiers qui a sa propre politique.</p>"
        "<h2>Contact et réclamation</h2>"
        "<p>Responsable : Maxime Silla Pellicer (Sillapps), %s.</p>"
        "<p>Vous pouvez adresser une réclamation à la CNIL, 3 Place de Fontenoy, TSA 80715, "
        "75334 Paris Cedex 07, %s.</p>"
        "</div>"
    ) % (
        a("https://policies.google.com/technologies/partner-sites",
          "policies.google.com/technologies/partner-sites"),
        a("https://docs.github.com/fr/site-policy/privacy-policies/github-general-privacy-statement",
          "déclaration de confidentialité de GitHub"),
        a("mailto:contact@sillapps.com", "contact@sillapps.com"),
        a("https://www.cnil.fr/", "www.cnil.fr"),
    )
    return page(ctx, "Confidentialité | Prix carburants",
                "Annonces Google AdSense avec consentement, aucune autre donnée collectée par le site.",
                "/confidentialite/", corps)


def page_404(ctx):
    corps = (
        "<h1>Page introuvable</h1>"
        '<div class="texte"><p>Cette page n\'existe pas ou plus. Une commune n\'a sa page que si au moins '
        "%d de ses stations ont déclaré un prix récent.</p>"
        "<p>%s ou choisissez un %s.</p></div>"
    ) % (SEUIL_COMMUNE, a("/", "Retour à l'accueil"), a("/#departements", "département"))
    return page(ctx, "Page introuvable | Prix carburants", "Cette page n'existe pas.", "/404.html", corps,
                robots="noindex")
