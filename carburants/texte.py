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
