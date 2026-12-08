# carburants.sillapps.com

Prix des carburants en France par commune et par département, mis à jour toutes les deux heures. Site statique généré par `build.py` (Python 3, bibliothèque standard seulement), publié par GitHub Pages.

Ce que le site fait mieux que les autres sites de prix : pages légères (12 Ko de HTML en moyenne pour une commune, un seul script externe : celui des annonces Google), chaque prix daté, prix de plus de 7 jours exclus des moyennes et des « moins cher », ruptures affichées, historique 30 jours par commune, écart avec la moyenne du département.

## Pages

| Page | URL | Condition |
|---|---|---|
| Accueil | `/` | toujours |
| Département | `/<departement>/` (ex. `/maine-et-loire/`) | au moins 5 stations avec un prix récent (`SEUIL_DEPARTEMENT`) |
| Commune | `/<departement>/<commune>/` (ex. `/maine-et-loire/angers/`) | au moins 2 stations avec un prix récent (`SEUIL_COMMUNE`) et un département qui a sa page. En `noindex,follow` et hors sitemap si aucun carburant n'a 2 prix récents (`SEUIL_COMPARAISON`) : rien à comparer |
| Guides | `/methode/` (comment les prix sont relevés et calculés), `/pourquoi-les-prix-varient/` (taxes, pétrole, marges, autoroutes, avec des chiffres du jour) | toujours |
| À propos, mentions légales, confidentialité | `/a-propos/`, `/mentions-legales/`, `/confidentialite/` | toujours |

Les guides et l'À propos sont liés depuis l'accueil (« Comprendre les prix ») et le pied de chaque page.

Mesure du 08/12/2026 : 1 670 pages de commune, dont 24 en noindex (deux stations avec un prix récent, mais pas pour le même carburant, comme Moissac). Avec un seuil de 3 stations, environ 950 pages de plus passeraient en noindex.

Au 30/11/2026 : 96 départements (les départements d'outre-mer ne sont pas dans le flux officiel) et environ 1 710 communes (le nombre bouge un peu d'un build à l'autre). Il n'y a pas de page par station (trop mince). Une station d'une commune sans page reste visible sur la page de son département (« 10 moins chères » et tableau « Prix par commune »).

Slugs : nom INSEE sans accents ni ponctuation (`slugifier`). Deux communes homonymes dans un même département : la moins peuplée prend le code INSEE en suffixe.

### Seuils (tous dans le code)

| Constante | Fichier | Valeur | Rôle |
|---|---|---|---|
| `FRAICHEUR_JOURS` | `carburants/historique.py` | 7 | Au-delà, un prix est affiché en gris avec sa date, hors moyennes et hors « moins cher » |
| `SEUIL_COMMUNE` | `carburants/modele.py` | 2 | Stations avec un prix récent pour qu'une commune ait sa page |
| `SEUIL_COMPARAISON` | `carburants/modele.py` | 2 | Prix récents d'un même carburant pour qu'une page de commune soit indexée |
| `SEUIL_DEPARTEMENT` | `carburants/modele.py` | 5 | Idem pour un département |
| `MIN_PRIX_MOYENNE_DEP` | `carburants/historique.py` | 3 | Prix récents minimum pour publier la moyenne d'un carburant dans un département |
| `TOP_DEP` | `carburants/modele.py` | 10 | Stations dans les listes « moins chères » d'un département |
| `RAYON_VOISINES_KM`, `NB_VOISINES` | `carburants/modele.py` | 25 km, 6 | Communes voisines d'une page de commune |
| `BORNES` | `carburants/sources.py` | gazole 1 à 3,5 €, E85 0,4 à 2 €... | Un prix hors bornes est une erreur de saisie et il est ignoré |
| `AGE_MAX_HEURES` | `build.py` | 48 | Au-delà, le build échoue |

**Pourquoi 7 jours.** Mesure du 30/11/2026 sur le flux instantané (31 000 prix) : 81 % des prix ont moins de 7 jours. Comparés aux prix de moins de 3 jours du même département, les prix de 3-4 jours sont 1,8 centime plus hauts (gazole), ceux de 5-6 jours 7,4 centimes, ceux de 7 à 13 jours 13 centimes et ceux de plus de 14 jours 21 centimes. Le marché baissait cette semaine-là ; en marché qui monte, l'écart est dans l'autre sens et un prix ancien remonte en tête des « moins cher » (le défaut relevé chez les concurrents). Une partie de l'écart vient aussi des stations rurales chères qui changent rarement leur prix. 7 jours couvre une semaine complète avec un week-end de fermeture. Pour passer à 5 jours : changer `FRAICHEUR_JOURS` (1 561 communes au lieu de 1 714).

### Phrases sur les 30 derniers jours

Les pages de commune et de département ont quelques phrases propres à chaque lieu, sous « Prix sur 30 jours » (calculs dans `carburants/historique.py`, mise en mots dans `carburants/texte.py`, assemblage dans `rendu.py`) :

- évolution du gazole et de l'E10 depuis le premier jour de la période, comparée au département (page de commune) ou à la France (page de département), et l'écart avec cette moyenne au début et aujourd'hui ;
- combien de jours la même station a eu le prix le plus bas (jours où au moins deux stations avaient un prix récent, égalités comprises, `MEME_STATION_JOURS_MIN` = 10 jours au moins) ;
- jour de la semaine le moins cher, seulement s'il passe un test de permutation (`JDS_*`). Le calcul porte sur les stations qui ont un prix récent tous les jours. Mesure du 08/12/2026 : 25 communes sur 1 289 pour le gazole, 43 sur 1 137 pour l'E10, aucun département. Sans le test, une commune sur quatre aurait eu une phrase due au hasard.

Une phrase n'est écrite que si les données la permettent ; sinon rien.

## Sources et licences

- Prix : flux officiels de [prix-carburants.gouv.fr](https://www.prix-carburants.gouv.fr/rubrique/opendata/), ministère de l'Économie (DGCCRF), [Licence Ouverte v2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/). Chaque page porte la mention « Source : prix-carburants.gouv.fr (ministère de l'Économie, DGCCRF), Licence Ouverte v2.0. Données mises à jour le … à … » avec les liens (nom du concédant et date de mise à jour, comme le demande la licence).
  - `https://donnees.roulez-eco.fr/opendata/instantane` : ZIP d'un XML ISO-8859-1, environ 1 Mo, toutes les 10 minutes environ. Prix actuels.
  - `https://donnees.roulez-eco.fr/opendata/jour/AAAAMMJJ` : état en fin de journée, pour l'historique.
  - Ruptures : le flux instantané n'en contient plus (vérifié le 30/11/2026), elles viennent de l'API v2 `data.economie.gouv.fr` (jeu `prix-des-carburants-en-france-flux-instantane-v2`, champs `id` et `rupture` seulement, 3 Mo). Si le flux instantané en contient de nouveau, il est prioritaire.
  - Le flux ne donne ni nom ni enseigne de station : une station est désignée par son adresse et sa commune, jamais par une enseigne inventée.
- Communes : référentiel de [geo.api.gouv.fr](https://geo.api.gouv.fr/) (INSEE), Licence Ouverte (communes actuelles et anciennes communes déléguées ou associées).
- Police : Barlow Semi Condensed (SIL Open Font License 1.1, `static/fonts/OFL-Barlow.txt`), servie par le site.

## Rattachement des stations aux communes

`carburants/communes.py`, dans cet ordre : code postal avec une seule commune ; nom normalisé identique parmi les communes du code postal ; ancien nom de commune (commune déléguée ou associée : « Malesherbes » va dans Le Malesherbois) ; nom qui commence ou contient le nom déclaré ; commune la plus proche par coordonnées (15 km au plus) ; mêmes étapes dans le département quand le code postal est inconnu (CEDEX).

Le dépôt garde :
- `data/stations-communes.csv` : station → code INSEE et méthode (environ 200 Ko). Une station déjà connue n'est jamais recalculée.
- `data/communes.csv` : les communes qui ont ou ont eu une station (nom, département, codes postaux, centre, population).
- `data/corrections-stations.csv` : corrections à la main (`station,insee,commentaire`), prioritaires.

Le référentiel complet n'est téléchargé que si une station inconnue apparaît. Au 30/11/2026 : 9 830 stations, 0 non résolue dans le flux instantané, 60 rattachées par coordonnées seules (`methode = cp+gps`, à regarder en premier en cas de doute). Le test `test_table_de_correspondance` vérifie un échantillon réel (Angers, Paris, codes CEDEX).

## Historique

- Dans le dépôt : `data/historique/AAAA-MM.csv`, une ligne par jour et par zone (code département ou `FR`), une colonne par carburant (moyenne des prix récents en fin de journée). Environ 150 Ko par mois, 1,8 Mo par an (450 Ko par an compressé par git).
- Hors dépôt : `.cache/jours/AAAAMMJJ.json`, les prix de chaque station sur les 29 derniers jours, extraits des fichiers `/jour/`. Ils servent aux courbes par commune et sont gardés entre deux builds par `actions/cache` : un build ne télécharge que le jour qui manque.

## Lancer

```sh
python3 build.py              # télécharge et construit _site/ (45 s la première fois, 10 s ensuite)
python3 build.py --hors-ligne # seulement le cache local (.cache/)
python3 -m unittest           # tests (échantillon réel dans tests/fixtures/, et _site/ s'il existe)
python3 -m http.server 8783 --bind 127.0.0.1 -d _site
```

## Publication

`.github/workflows/build.yml` : toutes les 2 heures de 5 h à 21 h UTC, et à la main (`workflow_dispatch`). Build, tests, commit des seuls fichiers de `data/` s'ils ont changé (en pratique une fois par jour, quand la journée de la veille est publiée : ces commits gardent les crons actifs), puis déploiement de `_site/` sur GitHub Pages. Dépôt public : minutes gratuites. Durée d'un run : environ 1 minute.

Réglages GitHub à faire une fois (session principale) : dépôt public `Sillapps/sillapps-web-carburants`, Settings > Pages > Source : GitHub Actions, domaine `carburants.sillapps.com` (le fichier `CNAME` est écrit dans `_site/`), enregistrement DNS CNAME `carburants` vers `sillapps.github.io`.

## Si une source tombe

- Flux instantané en panne : 3 essais, puis la dernière copie valide du cache. Le site affiche la vraie date des données. Si elles ont plus de 48 h, le build échoue (run rouge dans Actions) et le site en ligne garde sa version précédente : jamais de page vide ou fausse.
- Ruptures indisponibles : copie de moins de 24 h, sinon pages sans ruptures.
- Fichier `/jour/` absent : le jour manque sur les courbes (trou dans la ligne), il sera rattrapé au build suivant tant qu'il a moins de 30 jours.
- geo.api.gouv.fr en panne : les nouvelles stations attendent le build suivant ; les autres pages ne changent pas.

## Publicité (AdSense, actif depuis le 30/11/2026)

- Éditeur `ca-pub-9295141541441834`, bloc d'annonces responsive `data-ad-slot="9361932696"`.
- Réglages dans `carburants/rendu.py`, seul endroit à changer : `ADS_ENABLED`, `ADS_CLIENT`, `ADS_SLOT`, `ADS_HEAD` (le script `adsbygoogle.js`, une fois dans le `<head>` de chaque page) et `ADS_BLOC`. Remettre `ADS_ENABLED = False` masque tout.
- Emplacements : `<div class="ad-slot" data-slot="...">`, deux par page au plus (après le premier bloc de prix, en bas), avec la mention « Publicité » au-dessus et une hauteur réservée (310 px, largeur de l'écran + 30 px sur mobile, mesurée sur les blocs responsives) pour éviter le décalage. Pas d'emplacement sur la 404 ni sur les pages fixes.
- `static/ads.txt` : `google.com, pub-9295141541441834, DIRECT, f08c47fec0942fa0`.
- Consentement : message RGPD certifié de Google, configuré dans AdSense et chargé par le même script. Pas de bandeau maison. Le bouton « Gérer les cookies » du pied de page rouvre ce message (`googlefc.showRevocationMessage`).
- `/confidentialite/` décrit les cookies de Google, la base légale (consentement) et le retrait du choix.
- Les tests n'acceptent qu'un seul domaine tiers, `pagead2.googlesyndication.com`, et vérifient `ads.txt` et le bouton « Gérer les cookies ».

## Maintenance mensuelle (10 minutes)

1. Actions : les derniers runs sont verts, un commit « Données du … » par jour.
2. Ouvrir l'accueil : date du jour, moyennes plausibles, courbe sans trou, annonces affichées.
3. Ouvrir une grande ville (`/bouches-du-rhone/marseille/`) et une petite commune : prix datés du jour ou de la veille.
4. `grep -c cp+gps data/stations-communes.csv` : si de nouvelles lignes apparaissent, en vérifier deux ou trois et corriger dans `data/corrections-stations.csv` si besoin.
5. Search Console : pages exclues ou en erreur.

## Arborescence

```
build.py                 orchestration (téléchargements, données, écriture de _site/)
carburants/sources.py    lecture des flux XML et de l'API des ruptures
carburants/communes.py   rattachement aux communes, tables du dépôt
carburants/historique.py fraîcheur, moyennes quotidiennes, CSV mensuels
carburants/modele.py     stations, communes, départements, seuils de pages
carburants/rendu.py      pages HTML, textes, JSON-LD, emplacements de pub
carburants/graphique.py  courbes SVG
carburants/texte.py      prix, dates, « à »/« au »/« aux » devant un nom de commune
static/                  style.css, police, favicon (copiés dans _site/)
data/                    tables et historique conservés dans le dépôt
tests/                   tests et échantillon réel du 30/11/2026
```
