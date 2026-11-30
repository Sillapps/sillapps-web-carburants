"""Courbes en SVG, générées au build, lisibles sans JavaScript."""

from html import escape

L, H = 360, 190
MG, MD, MH, MB = 40, 10, 10, 24  # marges gauche, droite, haut, bas


def _prix(v):
    return ("%.2f" % v).replace(".", ",")


def courbe(series, jours, titre):
    """series : [(classe css, libellé, [valeur ou None par jour], pointillé)]
    jours : [date] (même longueur que chaque série). Renvoie un <svg> ou ''."""
    vals = [v for _c, _l, pts, _p in series for v in pts if v is not None]
    if len(vals) < 4 or len(jours) < 7:
        return ""
    lo, hi = min(vals), max(vals)
    pas = 0.01
    for p in (0.01, 0.02, 0.05, 0.1, 0.2, 0.5):
        pas = p
        if (hi - lo) / p <= 4:
            break
    lo = (int(lo / pas + 1e-9)) * pas
    hi = (int(hi / pas - 1e-9) + 1) * pas
    if hi - lo < pas:
        hi = lo + pas
    n = len(jours)
    lw, lh = L - MG - MD, H - MH - MB

    def x(i):
        return MG + (lw * i / (n - 1) if n > 1 else lw / 2)

    def y(v):
        return MH + lh * (1 - (v - lo) / (hi - lo))

    out = [
        '<svg class="courbe" viewBox="0 0 %d %d" role="img" aria-label="%s">' % (L, H, escape(titre)),
    ]
    v = lo
    while v <= hi + 1e-9:
        yy = y(v)
        out.append('<line class="grille" x1="%d" x2="%d" y1="%.1f" y2="%.1f"/>' % (MG, L - MD, yy, yy))
        out.append('<text class="axe" x="%d" y="%.1f" text-anchor="end">%s</text>' % (MG - 5, yy + 3.5, _prix(v)))
        v += pas
    for i in sorted({0, n // 2, n - 1}):
        d = jours[i]
        anchor = "start" if i == 0 else "end" if i == n - 1 else "middle"
        out.append(
            '<text class="axe" x="%.1f" y="%d" text-anchor="%s">%02d/%02d</text>'
            % (x(i), H - 6, anchor, d.day, d.month)
        )
    for cls, _lib, pts, pointille in series:
        segs, cur = [], []
        for i, v in enumerate(pts):
            if v is None:
                if cur:
                    segs.append(cur)
                cur = []
            else:
                cur.append("%.1f,%.1f" % (x(i), y(v)))
        if cur:
            segs.append(cur)
        for seg in segs:
            if len(seg) == 1:
                cx, cy = seg[0].split(",")
                out.append('<circle class="%s" cx="%s" cy="%s" r="2"/>' % (cls, cx, cy))
            else:
                out.append(
                    '<polyline class="%s%s" points="%s"/>' % (cls, " pointille" if pointille else "", " ".join(seg))
                )
        # Dernier point marqué.
        last = [(i, v) for i, v in enumerate(pts) if v is not None]
        if last and not pointille:
            i, v = last[-1]
            out.append('<circle class="%s point" cx="%.1f" cy="%.1f" r="3"/>' % (cls, x(i), y(v)))
    out.append("</svg>")
    legende = "".join(
        '<li><span class="trait %s%s"></span>%s</li>' % (cls, " pointille" if p else "", escape(lib))
        for cls, lib, _pts, p in series
    )
    return '<figure class="graphe">%s<figcaption><ul class="legende">%s</ul></figcaption></figure>' % (
        "".join(out),
        legende,
    )
