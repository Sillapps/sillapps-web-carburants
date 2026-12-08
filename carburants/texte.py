"""Mise en forme française : prix, écarts, dates, prépositions devant un nom de commune."""

import re

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
NBSP = " "
MOINS = "−"  # signe moins typographique (pas un tiret)


def prix(v, dec=3):
    return ("%.*f" % (dec, v)).replace(".", ",")


def euro(v, dec=3):
    return prix(v, dec) + NBSP + "€"


def ecart_euro(d):
    """+0,021 € / −0,004 € / 0,000 €"""
    if abs(d) < 0.0005:
        return "0,000" + NBSP + "€"
    signe = "+" if d > 0 else MOINS
    return signe + prix(abs(d)) + NBSP + "€"


def centimes(d):
    """0.021 -> '2,1 centimes' ; 0.01 -> '1 centime'."""
    c = round(abs(d) * 100, 1)
    if c == int(c):
        n = int(c)
        txt = str(n)
    else:
        txt = ("%.1f" % c).replace(".", ",")
        n = c
    return "%s centime%s" % (txt, "s" if n >= 2 else "")


def phrase_ecart(d, reference):
    """'2 centimes sous la moyenne du département', '1 centime au-dessus de ...', 'au niveau de ...'."""
    if abs(d) < 0.0005:
        return "au niveau de " + reference
    return "%s %s %s" % (centimes(d), "au-dessus de" if d > 0 else "sous", reference)


def heure(dt):
    return "%d%sh%s%02d" % (dt.hour, NBSP, NBSP, dt.minute)


def date_longue(dt, annee=True):
    s = "%s %d %s" % (JOURS[dt.weekday()], dt.day, MOIS[dt.month - 1])
    if annee:
        s += " %d" % dt.year
    return s


def date_courte(dt):
    return "%02d/%02d" % (dt.day, dt.month)


def date_heure_courte(dt):
    return "%02d/%02d %02d:%02d" % (dt.day, dt.month, dt.hour, dt.minute)


def a_ville(nom):
    """à Angers, au Mans, aux Ulis, à La Rochelle."""
    if nom.startswith("Le "):
        return "au " + nom[3:]
    if nom.startswith("Les "):
        return "aux " + nom[4:]
    return "à " + nom


def de_ville(nom):
    """d'Angers, du Mans, des Ulis, de Paris, de La Rochelle."""
    if nom.startswith("Le "):
        return "du " + nom[3:]
    if nom.startswith("Les "):
        return "des " + nom[4:]
    if nom[:1].upper() in "AEIOUYÉÈÊÂÎÔÛ":
        return "d'" + nom
    return "de " + nom


PETITS = {"de", "du", "des", "la", "le", "les", "et", "d", "l", "à", "au", "aux", "sur", "en"}


def adresse_propre(a):
    """596 AVENUE DE TREVOUX -> 596 Avenue de Trevoux. Laisse intactes les adresses déjà en casse mixte."""
    a = " ".join((a or "").split())
    a = re.sub(r"\s*[\u2013\u2014]\s*", " - ", a)
    if not a or a != a.upper():
        return a
    mots = re.split(r"(\s+|'|-)", a.lower())
    out = []
    for i, w in enumerate(mots):
        if not w or w.isspace() or w in ("'", "-"):
            out.append(w)
            continue
        if i > 0 and w in PETITS:
            out.append(w)
        elif re.match(r"^(rn|rd|cd|zi|za|zac|n|d)\d*$", w):
            out.append(w.upper())
        else:
            out.append(w[:1].upper() + w[1:])
    return "".join(out)


def nombre(n):
    """8463 -> 8 463 (espace fine insécable)."""
    return "{:,}".format(n).replace(",", "\u202f")


def pluriel(n, mot, mots=None):
    return "%s %s" % (nombre(n), mot if n < 2 else (mots or mot + "s"))


# ------------------------------------------------------------ phrases sur les 30 derniers jours
# Les chiffres viennent de historique.py ; ces fonctions ne font que les mettre en mots.

LE_CARBURANT = {"gazole": "le gazole", "e10": "le SP95-E10", "sp98": "le SP98", "sp95": "le SP95",
                "e85": "l'E85", "gplc": "le GPLc"}
# En dessous d'un demi-centime, une variation n'est pas présentée comme une hausse ou une baisse.
STABLE = 0.005


def date_jour_mois(d):
    """1er novembre, 9 novembre."""
    return "%s %s" % ("1er" if d.day == 1 else str(d.day), MOIS[d.month - 1])


def _sens(d):
    return 0 if abs(d) < STABLE else (1 if d > 0 else -1)


def _variation(d):
    s = _sens(d)
    if s == 0:
        return "n'a presque pas bougé"
    return "a %s de %s" % ("augmenté" if s > 0 else "baissé", centimes(d))


def _position(e, de=False):
    if abs(e) < 0.0005:
        return "du même niveau" if de else "au même niveau"
    return "%s %s" % (centimes(e), "au-dessus" if e > 0 else "en dessous")


def phrase_tendance(carb, depuis, avant, maintenant, ref_avant, ref_maintenant, lieu, ref, sujet, ref_nom):
    """Évolution d'un prix moyen depuis `depuis`, comparée à une moyenne de référence.

    lieu : « à Angers » / « dans le département » ; ref : « en moyenne dans le département » / « en France » ;
    sujet : « la moyenne d'Angers » / « la moyenne du département » ; ref_nom : « la moyenne du département ».
    """
    dl, dr = maintenant - avant, ref_maintenant - ref_avant
    phr = "Depuis le %s, %s %s %s" % (date_jour_mois(depuis), LE_CARBURANT[carb], _variation(dl), lieu)
    if _sens(dl) == _sens(dr) and (_sens(dl) == 0 or centimes(dl) == centimes(dr)):
        phr += ", comme %s." % ref
    elif _sens(dl) == _sens(dr):
        phr += ", contre %s %s." % (centimes(dr), ref)
    else:
        phr += ", alors qu'il %s %s." % (_variation(dr), ref)
    e0, e1 = avant - ref_avant, maintenant - ref_maintenant
    if abs(e1 - e0) >= 0.01:
        de = _position(e0, de=True)
        phr += " Par rapport à %s, %s est passée %s à %s." % (
            ref_nom, sujet, de if de.startswith("du ") else "de " + de, _position(e1))
    return phr


def phrase_meme_station(carb, jours, comparables, egalites, adresse, depuis, tous_les_jours, aujourdhui):
    """Combien de jours la même station a eu le prix le plus bas.

    tous_les_jours : chaque jour de la période avait au moins deux prix récents ;
    aujourdhui : cette station a aussi le prix le plus bas aujourd'hui.
    """
    if tous_les_jours:
        periode = "Sur les %d derniers jours" % comparables
    else:
        periode = "Sur %d jours depuis le %s" % (comparables, date_jour_mois(depuis))
    le = LE_CARBURANT[carb]
    if jours == comparables:
        phr = "%s, %s le moins cher était toujours à la même station : %s" % (periode, le, adresse)
        phr += " (certains jours à égalité avec une autre)." if egalites else "."
        return phr
    if jours * 2 >= comparables:
        phr = "%s, la même station a eu %s le moins cher %d jours sur %d" % (periode, le, jours, comparables)
        if egalites:
            phr += " (dont %d à égalité avec une autre)" % egalites
        phr += " : %s." % adresse
        if not aujourdhui:
            phr += " Aujourd'hui, c'est une autre station."
        return phr
    return ("La station la moins chère change souvent. %s, aucune n'a eu %s le moins cher plus de %d jours sur %d."
            % (periode, le, jours, comparables))


def phrase_jour_semaine(carb, jour, ecart, semaines):
    """Jour de la semaine où le prix était le plus bas (seulement si historique.jour_le_moins_cher l'a trouvé)."""
    nom = JOURS[jour]
    return ("Sur la période, le %s a été le jour le moins cher pour %s : les %d %ss comparés, le prix en fin "
            "de journée était sous la moyenne de la semaine, de %s en moyenne."
            % (nom, LE_CARBURANT[carb], semaines, nom, centimes(ecart)))
