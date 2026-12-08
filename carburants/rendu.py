"""Pages HTML du site."""

import json
from datetime import timedelta
from html import escape

from . import texte as T
from .graphique import courbe
from . import historique as H
from .historique import FRAICHEUR_JOURS, MIN_PRIX_MOYENNE_DEP
from .modele import SEUIL_COMMUNE, SEUIL_COMPARAISON, SEUIL_DEPARTEMENT, TOP_DEP
from .sources import BORNES, NOMS, ORDRE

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
        "<li>%s</li><li>%s</li><li>%s</li><li>%s</li><li>%s</li>%s<li>%s</li><li>%s</li>"
        "</ul></div></footer>"
    ) % (
        a(URL_SOURCE, "prix-carburants.gouv.fr"),
        a(URL_LICENCE, "Licence Ouverte v2.0"),
        maj_ligne(ctx),
        a("/a-propos/", "À propos"),
        a("/methode/", "Méthode"),
        a("/pourquoi-les-prix-varient/", "Pourquoi les prix varient"),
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
        "<h2>Comprendre les prix</h2>"
        '<ul class="texte guides">'
        "<li>%s : la source officielle, les prix de plus de %d jours, les ruptures et les moyennes.</li>"
        "<li>%s : les taxes, le pétrole, les marges et les autoroutes.</li>"
        "<li>%s : qui publie ce site et comment signaler une erreur.</li></ul>"
        "%s"
    ) % (
        maj_ligne(ctx), " ".join(intro), tableau_nat,
        T.pluriel(ctx["nb_pages_communes"], "commune"), SEUIL_COMMUNE,
        ad_slot("accueil-haut"), graphe or "<p>Historique pas encore disponible.</p>",
        moins, plus, tous,
        a("/methode/", "Comment les prix sont relevés et calculés"), FRAICHEUR_JOURS,
        a("/pourquoi-les-prix-varient/", "Pourquoi les prix varient"),
        a("/a-propos/", "À propos"),
        ad_slot("accueil-bas"),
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


# ---------------------------------------------------------------- 30 derniers jours

def _debut_tendance(ctx, valeur_lieu, valeur_ref):
    """Premier des 3 premiers jours de la période où les deux moyennes existent : (jour, lieu, ref)."""
    for j in ctx["jours_30"][:3]:
        v0, r0 = valeur_lieu(j.isoformat()), valeur_ref(j.isoformat())
        if v0 and r0:
            return j, v0, r0
    return None


def _meme_station(ctx, stations, mini, k, avec_commune, m):
    """Phrase sur la station la plus souvent la moins chère, ou None."""
    fpj = ctx["frais_par_jour"]
    if not fpj or len(mini.get(k, [])) < 2:
        return None
    pj = H.par_jour(fpj, [s["id"] for s in stations], k)
    res = H.plus_souvent_moins_chere(pj)
    if res is None:
        return None
    sid, jours, comparables, egalites = res
    st = next(s for s in stations if s["id"] == sid)
    adr = T.adresse_propre(st["adresse"]) or "adresse non renseignée"
    if avec_commune:
        adr += " (%s)" % m["communes"][st["insee"]]["nom"]
    best = mini[k][0]["statuts"][k][1]
    auj = sid in {s["id"] for s in mini[k] if abs(s["statuts"][k][1] - best) < 0.0005}
    debut = min(j for j, prix in pj.items() if len(prix) >= 2)
    return T.phrase_meme_station(k, jours, comparables, egalites, e(adr), debut,
                                 comparables == len(fpj), auj)


def _jour_semaine(ctx, stations, ks):
    fpj = ctx["frais_par_jour"]
    for k in ks:
        serie = H.moyenne_panel(H.par_jour(fpj, [s["id"] for s in stations], k), len(fpj))
        res = H.jour_le_moins_cher(serie) if serie else None
        if res:
            return T.phrase_jour_semaine(k, *res)
    return None


def texte_30_jours_commune(m, c, ctx):
    """Phrases propres à la commune, tirées de son historique. Liste vide si les données ne disent rien."""
    d = m["deps"][c["dep"]]
    h = ctx["historique"]
    sc = ctx["series_communes"].get(c["insee"], {})
    nom = c["nom"]
    phrases = []
    if len(c["stations"]) < len(d["stations"]):
        for k in ("gazole", "e10"):
            if k not in c["moy"] or k not in d["moy"]:
                continue
            deb = _debut_tendance(ctx, lambda j: sc.get(j, {}).get(k),
                                  lambda j: h.get(j, {}).get(d["code"], {}).get(k))
            if deb:
                j, v0, r0 = deb
                phrases.append(T.phrase_tendance(
                    k, j, v0, c["moy"][k][0], r0, d["moy"][k][0], T.a_ville(nom),
                    "en moyenne dans le département", "la moyenne " + T.de_ville(nom), "la moyenne du département"))
    k = next((k for k in ("gazole", "e10", "sp98", "sp95", "e85", "gplc") if len(c["mini"].get(k, [])) >= 2), None)
    if k:
        phr = _meme_station(ctx, c["stations"], c["mini"], k, False, m)
        if phr:
            phrases.append(phr)
    phr = _jour_semaine(ctx, c["stations"], ("gazole", "e10"))
    if phr:
        phrases.append(phr)
    return phrases


def texte_30_jours_departement(m, d, ctx):
    h = ctx["historique"]
    phrases = []
    for k in ("gazole", "e10"):
        if k not in d["moy"] or k not in m["nat"]:
            continue
        deb = _debut_tendance(ctx, lambda j: h.get(j, {}).get(d["code"], {}).get(k),
                              lambda j: h.get(j, {}).get("FR", {}).get(k))
        if deb:
            j, v0, r0 = deb
            phrases.append(T.phrase_tendance(
                k, j, v0, d["moy"][k][0], r0, m["nat"][k][0], "dans le département", "en France",
                "la moyenne du département", "la moyenne nationale"))
    k = next((k for k in ("gazole", "e10") if len(d["mini"].get(k, [])) >= 2), None)
    if k:
        phr = _meme_station(ctx, d["stations"], d["mini"], k, True, m)
        if phr:
            phrases.append(phr)
    phr = _jour_semaine(ctx, d["stations"], ("gazole", "e10"))
    if phr:
        phrases.append(phr)
    return phrases


def bloc_30_jours(phrases):
    return '<div class="texte bilan">%s</div>' % "".join("<p>%s</p>" % p for p in phrases) if phrases else ""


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

    bilan = bloc_30_jours(texte_30_jours_departement(m, d, ctx))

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
        + ("<h2>Évolution sur 30 jours</h2>%s%s" % (bilan, graphe) if graphe or bilan else "")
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

    bilan = bloc_30_jours(texte_30_jours_commune(m, c, ctx))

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
        + ("<h2>Prix sur 30 jours %s</h2>%s%s%s" % (e(T.a_ville(nom)), bilan, graphe, recap)
           if graphe or bilan else "")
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
    # Rien à comparer (un seul prix récent par carburant) : en ligne, mais pas dans les moteurs.
    return page(ctx, titre, desc, c["chemin"], corps, ld, robots=None if c["indexer"] else "noindex,follow")


# ---------------------------------------------------------------- pages fixes

URL_GUIDE_FISCALITE = (
    "https://www.ecologie.gouv.fr/sites/default/files/documents/"
    "Guide%202026%20sur%20fiscalit%C3%A9%20des%20%C3%A9nergies.pdf"
)
# Accise sur les énergies (ex-TICPE), en euros par litre, France continentale, en vigueur
# depuis le 1er août 2025. Source : article L. 312-35 du CIBS et « Guide 2026 sur la fiscalité
# des énergies » du ministère de la Transition écologique (annexe 3). Le guide donne deux
# montants différents pour le SP95-E10 (67,02 et 67,50 € par hectolitre) : il n'est pas cité.
ACCISE_LITRE = {"gazole": 0.6075, "sp95": 0.6902, "sp98": 0.6902, "e85": 0.1183}
TVA = 0.20


def _bornes():
    groupes = [("gazole, SP95, SP95-E10 et SP98", ("gazole", "sp95", "e10", "sp98")), ("E85", ("e85",)),
               ("GPLc", ("gplc",))]
    out = []
    for lib, ks in groupes:
        lo, hi = BORNES[ks[0]]
        assert all(BORNES[k] == (lo, hi) for k in ks)
        out.append("%s entre %s et %s le litre" % (lib, T.euro(lo, 2), T.euro(hi, 2)))
    return " ; ".join(out)


def page_methode(ctx):
    debut = ctx.get("debut_historique")
    corps = (
        fil([("Accueil", "/"), ("Méthode", "/methode/")])
        + "<h1>Comment les prix sont relevés et calculés</h1>"
        '<div class="texte">'
        "<p>Les prix affichés ici sont ceux que les stations-service déclarent elles-mêmes à l'administration. "
        "Ce site ne relève aucun prix sur place : il reprend les données publiques, les trie et fait les calculs "
        "expliqués sur cette page.</p>"
        "<h2>La source</h2>"
        "<p>Les stations-service déclarent leurs prix de vente sur le site du gouvernement %s, à chaque changement. "
        "Le ministère de l'Économie (DGCCRF) publie ces déclarations en données ouvertes, sous %s. "
        "Deux fichiers servent ici :</p>"
        "<ul><li>le flux instantané, avec le dernier prix de chaque station et la date à laquelle il a été "
        "déclaré ;</li>"
        "<li>le fichier de chaque journée, qui donne les prix en fin de journée et sert à l'historique.</li></ul>"
        "<p>Le site relit ces données toutes les deux heures, de 6 h à 22 h (7 h à 23 h en été). La date et "
        "l'heure des données sont écrites en haut et en bas de chaque page. %s</p>"
        "<h2>Prix récents et prix anciens</h2>"
        "<p>Une station peut oublier de mettre son prix à jour. Un prix déclaré il y a plus de %d jours "
        "reste affiché, en gris et avec sa date, mais il ne compte ni dans les moyennes ni dans les "
        "« moins cher ». Le 30/11/2026, les prix du gazole de plus de 7 jours étaient en moyenne 13 centimes "
        "plus hauts que ceux du jour dans le même département. Sept jours couvrent une semaine entière, "
        "week-end compris, pour les stations qui ne changent leur prix qu'une fois par semaine.</p>"
        "<h2>Prix écartés</h2>"
        "<p>Un prix hors de ces limites est une erreur de saisie et il n'est pas affiché : %s.</p>"
        "<h2>Ruptures</h2>"
        "<p>Une station peut signaler qu'un carburant manque. Le tableau affiche alors « Rupture » avec la date "
        "de début, et le prix n'est pas compté. Les ruptures viennent de l'API de data.economie.gouv.fr, qui "
        "publie les mêmes déclarations.</p>"
        "<h2>Moyennes</h2>"
        "<p>La moyenne d'une commune, d'un département ou de la France est la moyenne simple des prix récents "
        "des stations, sans tenir compte des volumes vendus. Un département n'a de moyenne pour un carburant "
        "qu'avec au moins %d prix récents. L'historique garde chaque jour la moyenne de chaque département, "
        "calculée sur les prix en fin de journée.</p>"
        "<h2>Le moins cher</h2>"
        "<p>La station la moins chère est celle qui a le prix récent le plus bas. À prix égal, la station qui "
        "a déclaré son prix le plus récemment passe en premier. La page d'un département donne les %d prix "
        "les plus bas pour chaque carburant.</p>"
        "<h2>Communes et départements</h2>"
        "<p>Les données ne donnent ni le nom ni l'enseigne des stations : une station est désignée par son adresse. "
        "Chaque station est rattachée à une commune avec son code postal, le nom de la ville déclaré et ses "
        "coordonnées, comparés au référentiel des communes de l'INSEE publié par %s (Licence Ouverte). "
        "Une commune a sa page quand au moins %d de ses stations ont un prix de moins de %d jours, un département "
        "quand au moins %d stations en ont un. Les autres stations restent visibles sur la page de leur "
        "département.</p>"
        "<h2>Les phrases sur les 30 derniers jours</h2>"
        "<p>Les pages de commune et de département résument le mois écoulé en quelques phrases, recalculées "
        "à chaque mise à jour à partir des prix en fin de journée :</p>"
        "<ul><li>l'évolution : la moyenne du premier jour de la période comparée à celle d'aujourd'hui, et la "
        "même chose pour le département ou pour la France ;</li>"
        "<li>la station la moins chère : le nombre de jours où chaque station a eu le prix le plus bas, égalités "
        "comprises, en ne comptant que les jours où au moins deux stations avaient un prix récent ;</li>"
        "<li>le jour de la semaine : il n'est cité que s'il a été sous la moyenne de sa semaine chaque semaine, "
        "nettement plus bas que les autres jours, et si un écart pareil sort moins d'une fois sur cent quand "
        "on mélange les jours au hasard. Seules comptent les stations qui ont eu un prix récent tous les jours. "
        "Sur la plupart des pages, rien n'est dit : un mois de données suffit rarement à montrer une "
        "habitude.</li></ul>"
        "<p>Pour comprendre d'où viennent les écarts de prix, voir %s.</p>"
        "<h2>Erreurs</h2>"
        "<p>Les prix sont ceux déclarés par les stations, et le prix affiché à la pompe fait foi. Pour signaler "
        "une erreur, voir %s.</p>"
        "</div>"
    ) % (
        a("https://www.prix-carburants.gouv.fr/", "prix-carburants.gouv.fr"),
        a(URL_LICENCE, "Licence Ouverte v2.0"),
        "L'historique des moyennes commence le %s %d." % (T.date_jour_mois(debut), debut.year) if debut else "",
        FRAICHEUR_JOURS,
        _bornes(),
        MIN_PRIX_MOYENNE_DEP,
        TOP_DEP,
        a("https://geo.api.gouv.fr/", "geo.api.gouv.fr"),
        SEUIL_COMMUNE, FRAICHEUR_JOURS, SEUIL_DEPARTEMENT,
        a("/pourquoi-les-prix-varient/", "la page Pourquoi les prix varient"),
        a("/a-propos/#erreur", "la page À propos"),
    )
    return page(ctx, "Comment les prix des carburants sont relevés et calculés | Prix carburants",
                "Source officielle des prix, règle des prix de plus de %d jours, prix écartés, ruptures, "
                "calcul des moyennes et des phrases sur 30 jours." % FRAICHEUR_JOURS, "/methode/", corps)


def page_prix_varient(m, ctx):
    nat = m["nat"]
    taxes = ""
    g = nat.get("gazole")
    if g:
        v = g[0]
        acc, tva = ACCISE_LITRE["gazole"], v * TVA / (1 + TVA)
        taxes = (
            "<p>Avec le prix moyen du gazole aujourd'hui (%s le litre), l'accise (%s) et la TVA (%s) font %s, "
            "soit %d %% du prix payé.</p>" % (
                T.euro(v), T.euro(acc, 4), T.euro(tva), T.euro(acc + tva), round(100 * (acc + tva) / v)))
    aut = ""
    fr = [s for s in m["stations"] if s["statuts"].get("gazole", ("",))[0] == "frais"]
    sur = [s["statuts"]["gazole"][1] for s in fr if s["autoroute"]]
    hors = [s["statuts"]["gazole"][1] for s in fr if not s["autoroute"]]
    if len(sur) >= 20 and hors:
        ms, mh = sum(sur) / len(sur), sum(hors) / len(hors)
        aut = (" Aujourd'hui, le gazole y coûte en moyenne %s le litre, contre %s dans les autres stations, "
               "soit %s de plus (calcul sur %s d'autoroute avec un prix récent)." % (
                   T.euro(ms), T.euro(mh), T.centimes(ms - mh), T.pluriel(len(sur), "station")))
    lignes = "".join(
        '<tr><th scope="row">%s</th><td>%s</td></tr>' % (lib, val) for lib, val in (
            ("Gazole", T.euro(ACCISE_LITRE["gazole"], 4) + " le litre"),
            ("SP95 et SP98", T.euro(ACCISE_LITRE["sp98"], 4) + " le litre"),
            ("SP95-E10", "un peu moins que le SP95"),
            ("E85", T.euro(ACCISE_LITRE["e85"], 4) + " le litre"),
            ("GPLc", "20,71" + T.NBSP + "€ les 100 kg (le GPLc est taxé au poids)"),
        ))
    corps = (
        fil([("Accueil", "/"), ("Pourquoi les prix varient", "/pourquoi-les-prix-varient/")])
        + "<h1>Pourquoi le prix du carburant change d'une station à l'autre</h1>"
        '<div class="texte">'
        "<p>Le prix d'un litre additionne trois choses : le produit lui-même, ce qu'il coûte de l'amener à la "
        "pompe avec la marge du vendeur, et les taxes. Les taxes pèsent lourd, mais ce sont surtout les deux "
        "autres parts qui expliquent les écarts entre stations et d'une semaine à l'autre.</p>"
        "<h2>Ce qui compose le prix</h2>"
        "<ul><li>Le produit : du pétrole brut, raffiné en gazole ou en essence. Il s'achète en dollars sur les "
        "marchés mondiaux.</li>"
        "<li>La logistique et la marge : transport, stockage, frais de la station et bénéfice du "
        "distributeur.</li>"
        "<li>Les taxes : l'accise sur les énergies et la TVA.</li></ul>"
        "<h2>Les taxes : un montant fixe par litre, puis la TVA</h2>"
        "<p>L'accise sur les énergies (l'ancienne TICPE) est un montant fixe par litre. Elle ne dépend pas du prix "
        "du pétrole. Montants 2026, en France continentale :</p>"
        '<div class="defile"><table class="liste"><caption>Accise sur les énergies</caption>'
        '<thead><tr><th scope="col">Carburant</th><th scope="col">Montant</th></tr></thead>'
        "<tbody>%s</tbody></table></div>"
        "<p>La TVA, à 20 %%, s'ajoute ensuite sur le tout, accise comprise. Elle fait donc toujours un sixième du "
        "prix payé à la pompe. La Corse a ses propres taux.</p>"
        "%s"
        "<p>Comme l'accise ne bouge pas avec le pétrole, une baisse de 10 %% du prix du brut fait baisser le prix "
        "à la pompe de beaucoup moins de 10 %%.</p>"
        "<h2>Pourquoi deux stations proches n'affichent pas le même prix</h2>"
        "<ul><li>La concurrence. Là où plusieurs stations se font face, les prix se rapprochent. Une station "
        "isolée a moins de raisons de baisser les siens.</li>"
        "<li>Le type de station. Les stations des grandes surfaces vendent souvent le carburant avec une petite "
        "marge, pour faire venir des clients au magasin. Les données publiques ne donnent pas l'enseigne des "
        "stations : ce site ne peut donc pas comparer les enseignes.</li>"
        "<li>Le volume vendu. Une station qui vend peu répartit ses frais (personnel, entretien, cuves) sur "
        "moins de litres.</li>"
        "<li>La date de la livraison. Une station fixe son prix selon ce qu'elle a payé sa dernière livraison. "
        "Deux stations livrées à des jours différents n'ont pas le même coût.</li>"
        "<li>Les autoroutes. Les stations d'autoroute versent une redevance à la société d'autoroute, restent "
        "ouvertes jour et nuit et ont peu de concurrence.%s</li></ul>"
        "<h2>Pourquoi les prix changent d'une semaine à l'autre</h2>"
        "<ul><li>Le prix du pétrole brut, qui varie chaque jour sur les marchés.</li>"
        "<li>Le cours du dollar : le pétrole se paie en dollars, un euro plus faible rend le carburant plus "
        "cher.</li>"
        "<li>Les marges de raffinage, qui ne suivent pas toujours le brut et ne sont pas les mêmes pour le gazole "
        "et pour l'essence.</li>"
        "<li>Le délai : une baisse du brut met du temps à arriver à la pompe, le temps que les stations vendent "
        "le carburant déjà acheté.</li>"
        "<li>Les taxes, mais seulement quand la loi change. Le 1er août 2025, les majorations que chaque région "
        "pouvait ajouter ont été supprimées et remplacées par un tarif unique (hors Corse) de %s le litre "
        "de gazole.</li></ul>"
        "<p>Les courbes des pages de département et de commune montrent ces mouvements sur 30 jours. "
        "La %s explique comment les prix et les moyennes sont calculés.</p>"
        "<h2>Sources</h2>"
        "<p>Montants de l'accise : article L. 312-35 du code des impositions sur les biens et services, repris "
        "dans le %s du ministère de la Transition écologique. Prix du jour : %s (ministère de l'Économie, "
        "DGCCRF), %s.</p>"
        "</div>"
    ) % (
        lignes, taxes, aut, T.euro(ACCISE_LITRE["gazole"], 4),
        a("/methode/", "page Méthode"),
        a(URL_GUIDE_FISCALITE, "Guide 2026 sur la fiscalité des énergies"),
        a(URL_SOURCE, "prix-carburants.gouv.fr"), a(URL_LICENCE, "Licence Ouverte v2.0"),
    )
    return page(ctx, "Pourquoi le prix du carburant varie : taxes, pétrole, marges | Prix carburants",
                "Ce qui compose le prix d'un litre de gazole ou d'essence, la part des taxes (accise et TVA), "
                "et pourquoi les prix changent d'une station et d'une semaine à l'autre.",
                "/pourquoi-les-prix-varient/", corps)


def page_a_propos(ctx):
    debut = ctx.get("debut_historique")
    corps = (
        fil([("Accueil", "/"), ("À propos", "/a-propos/")])
        + "<h1>À propos de ce site</h1>"
        '<div class="texte">'
        "<p>Ce site donne le prix des carburants dans chaque commune et chaque département de France "
        "métropolitaine, avec la date de chaque prix. Il met de côté les prix trop anciens, pour que la station "
        "« la moins chère » le soit vraiment aujourd'hui.</p>"
        "<h2>Qui publie ce site</h2>"
        "<p>Sillapps, nom commercial de Maxime Silla Pellicer, entrepreneur individuel, qui en est l'éditeur. "
        "Contact : %s. Mentions légales complètes : %s.</p>"
        "<p>Le site est indépendant. Il n'est ni édité ni validé par l'administration. Il est financé par des "
        "annonces Google, affichées selon votre choix sur les cookies (voir la %s).</p>"
        "<h2>Les données</h2>"
        "<p>Les prix viennent des déclarations des stations-service, publiées par le ministère de l'Économie "
        "(DGCCRF) sur %s, sous %s. Le rattachement des stations aux communes utilise le référentiel de "
        "l'INSEE publié par %s (Licence Ouverte). Le détail des calculs est sur la page %s.</p>"
        "<h2>Mise à jour</h2>"
        "<p>Les prix sont relus toutes les deux heures, de 6 h à 22 h (7 h à 23 h en été). Chaque page indique "
        "l'heure des données. Une moyenne par département est ajoutée à l'historique chaque jour%s.</p>"
        '<h2 id="erreur">Signaler une erreur</h2>'
        "<p>Écrivez à %s en donnant l'adresse de la page, l'adresse de la station, le prix vu à la pompe, "
        "et le jour et l'heure.</p>"
        "<ul><li>Une station rattachée à la mauvaise commune, une adresse mal écrite, un prix aberrant qui "
        "passe : la correction est faite sur ce site.</li>"
        "<li>Un prix qui n'est pas le bon à la pompe : c'est la station qui l'a déclaré, et seule elle peut le "
        "corriger sur prix-carburants.gouv.fr. Le prix de la pompe fait foi.</li></ul>"
        "</div>"
    ) % (
        a("mailto:contact@sillapps.com", "contact@sillapps.com"),
        a("https://sillapps.com/legal.html", "sillapps.com/legal.html"),
        a("/confidentialite/", "politique de confidentialité"),
        a(URL_SOURCE, "prix-carburants.gouv.fr"),
        a(URL_LICENCE, "Licence Ouverte v2.0"),
        a("https://geo.api.gouv.fr/", "geo.api.gouv.fr"),
        a("/methode/", "Méthode"),
        (", depuis le %s %d" % (T.date_jour_mois(debut), debut.year)) if debut else "",
        a("mailto:contact@sillapps.com", "contact@sillapps.com"),
    )
    return page(ctx, "À propos | Prix carburants",
                "Qui publie ce site, d'où viennent les données, quand elles sont mises à jour et comment "
                "signaler une erreur.", "/a-propos/", corps)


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
