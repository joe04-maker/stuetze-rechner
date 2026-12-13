"""PDF-Ausgabe (Berechnungsausdruck) für das Streamlit-Programm.

Wandelt die HTML-Ausgabe der Rechenmodule (Kästen, Tabellen, Überschriften) in ein PDF um. Auf dem Bildschirm und
im PDF steht damit genau dasselbe. Benötigt nur reportlab und matplotlib (die Schrift DejaVu Sans liegt in matplotlib).

Hauptfunktion:  pdf_bericht(titel, untertitel, teile, notizen, querformat)  ->  PDF als bytes
  teile    Liste aus HTML-Texten (str) und Bildern (PNG als bytes), in der Reihenfolge der Ausgabe
  notizen  kurze HTML-Zeilen unter dem Titel (Randbedingungen, Last ...)
"""
import html as _htmllib
import io
import os
import re
from datetime import datetime
from html.parser import HTMLParser

import matplotlib

matplotlib.use("Agg")

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (BaseDocTemplate, Frame, Image, PageBreak, PageTemplate, Paragraph, Spacer,
                                Table, TableStyle)
from reportlab.platypus.flowables import HRFlowable

PROGRAMM = "Tragfähigkeit von Betonstützen · Berechnungsprogramm"
TINTE = "#222222"
GRAU = "#666666"
BLAU = "#1f3b57"
FARBE_UNB = "#6c8ebf"
FARBE_BEW = "#c0392b"

# ---------------------------------------------------------------------------------------------------------------
# Schriften (DejaVu Sans aus matplotlib: enthält Griechisch, Ø, ≤, →, ✔ …)
# ---------------------------------------------------------------------------------------------------------------
_FONT_OK = False


def _fonts():
    global _FONT_OK
    if _FONT_OK:
        return
    ordner = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
    for name, datei in (("DV", "DejaVuSans.ttf"), ("DV-B", "DejaVuSans-Bold.ttf"),
                        ("DV-I", "DejaVuSans-Oblique.ttf"), ("DV-BI", "DejaVuSans-BoldOblique.ttf")):
        pdfmetrics.registerFont(TTFont(name, os.path.join(ordner, datei)))
    pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV-I", boldItalic="DV-BI")
    _FONT_OK = True


# ---------------------------------------------------------------------------------------------------------------
# HTML -> einfacher Baum
# ---------------------------------------------------------------------------------------------------------------
class _Node:
    __slots__ = ("tag", "attrs", "kids")

    def __init__(self, tag, attrs=None):
        self.tag = tag
        self.attrs = attrs or {}
        self.kids = []


class _Baum(HTMLParser):
    VOID = {"br", "hr", "img", "meta", "input", "link"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.wurzel = _Node("root")
        self.stack = [self.wurzel]

    def handle_starttag(self, tag, attrs):
        n = _Node(tag, dict(attrs))
        self.stack[-1].kids.append(n)
        if tag not in self.VOID:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].kids.append(_Node(tag, dict(attrs)))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        self.stack[-1].kids.append(data)


def _baum(html_text):
    p = _Baum()
    p.feed(html_text)
    p.close()
    return p.wurzel


def _style(node):
    d = {}
    for teil in (node.attrs.get("style") or "").split(";"):
        if ":" in teil:
            k, v = teil.split(":", 1)
            d[k.strip().lower()] = v.strip()
    return d


_HEX = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")


def _farbe(text):
    m = _HEX.search(text or "")
    if not m:
        return None
    f = m.group(0)
    if len(f) == 4:                                   # #555 -> #555555 (HexColor liest 3 Stellen sonst falsch)
        f = "#" + "".join(c * 2 for c in f[1:])
    return f


def _em(text):
    m = re.search(r"([\d.]+)em", text or "")
    return float(m.group(1)) if m else None


# ---------------------------------------------------------------------------------------------------------------
# Text: Emojis ersetzen, Sonderzeichen für reportlab schützen
# ---------------------------------------------------------------------------------------------------------------
_EMOJI = (("✅", "✔"), ("⚠️", "⚠"), ("❌", "✘"))
_WEG = "📊📋🏗🚀📐⬇📄🔧📈️"


def _text(s):
    for a, b in _EMOJI:
        s = s.replace(a, b)
    s = "".join(c for c in s if c not in _WEG)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


_INLINE = {"b", "strong", "i", "em", "sub", "sup", "span", "br", "code", "small", "font", "a"}


def _inline(kids, pt):
    """Kinder -> reportlab-Markup (b, i, sub, super, font)."""
    out = []
    for k in kids:
        if isinstance(k, str):
            out.append(_text(k))
            continue
        t = k.tag
        if t == "br":
            out.append("<br/>")
            continue
        s = _inline(k.kids, pt)
        if t in ("b", "strong"):
            s = f"<b>{s}</b>"
        elif t in ("i", "em"):
            s = f"<i>{s}</i>"
        elif t == "sub":
            s = f"<sub>{s}</sub>"
        elif t == "sup":
            s = f"<super>{s}</super>"
        st = _style(k)
        attr = ""
        f = _farbe(st.get("color", ""))
        if f:
            attr += f' color="{f}"'
        bg = _farbe(st.get("background", ""))
        if bg:
            attr += f' backColor="{bg}"'
        e = _em(st.get("font-size", ""))
        if e and t not in ("sub", "sup"):
            attr += f' size="{pt * e:.1f}"'
        if attr:
            s = f"<font{attr}>{s}</font>"
        out.append(s)
    return "".join(out)


def _klartext(markup):
    return _htmllib.unescape(re.sub(r"<[^>]+>", "", markup))


# ---------------------------------------------------------------------------------------------------------------
# Absatzformate
# ---------------------------------------------------------------------------------------------------------------
_PS = {}


def _ps(size=9.0, bold=False, color=TINTE, align=TA_LEFT, vor=0.0, nach=3.0, einzug=0.0):
    key = (size, bold, color, align, vor, nach, einzug)
    if key not in _PS:
        _PS[key] = ParagraphStyle(f"s{len(_PS)}", fontName="DV-B" if bold else "DV", fontSize=size,
                                  leading=size * 1.4, textColor=colors.HexColor(color), alignment=align,
                                  spaceBefore=vor, spaceAfter=nach, leftIndent=einzug)
    return _PS[key]


def _para(markup, **kw):
    return Paragraph(markup, _ps(**kw))


_ALIGN = {"left": TA_LEFT, "right": TA_RIGHT, "center": TA_CENTER}


# ---------------------------------------------------------------------------------------------------------------
# Tabellen
# ---------------------------------------------------------------------------------------------------------------
def _tabelle(node, ctx):
    zeilen = []

    def sammle(n):
        for k in n.kids:
            if isinstance(k, _Node):
                if k.tag == "tr":
                    zeilen.append(k)
                elif k.tag in ("thead", "tbody", "tfoot"):
                    sammle(k)

    sammle(node)
    if not zeilen:
        return []
    tst = _style(node)
    reihen, ncol = [], 0
    for tr in zeilen:
        reihe, col = [], 0
        for c in tr.kids:
            if not isinstance(c, _Node) or c.tag not in ("td", "th"):
                continue
            span = int(c.attrs.get("colspan", 1) or 1)
            reihe.append(dict(col=col, span=span, th=(c.tag == "th"), kids=c.kids, st=_style(c)))
            col += span
        reihen.append(reihe)
        ncol = max(ncol, col)
    if ncol == 0:
        return []

    pad = 8.0                                    # links + rechts je 4 pt
    breite = ctx["breite"]
    gewaehlt = None
    rechenweg = node.attrs.get("class", "") == "rechenweg" and ncol == 3       # Formel | Eingesetzt | Ergebnis
    # Zahlentabellen dürfen die Schrift verkleinern, Listen behalten ihre Schrift und umbrechen die Zellen
    for pt in ((8.0,) if rechenweg else ((8.5, 8.0, 7.5, 7.0, 6.5, 6.0) if ncol > 2 else (8.5,))):
        nat, minw = [pad] * ncol, [pad] * ncol
        for reihe in reihen:
            for z in reihe:
                z["markup"] = _inline(z["kids"], pt).strip()
                fett = z["th"] or z["st"].get("font-weight", "") in ("bold", "600", "700")
                z["fett"] = fett
                if z["span"] != 1:
                    continue
                font = "DV-B" if fett else "DV"
                klar = _klartext(z["markup"])
                w = pdfmetrics.stringWidth(klar, font, pt) + pad
                wmin = max([pdfmetrics.stringWidth(x, font, pt) for x in klar.split()] or [0]) + pad
                nat[z["col"]] = max(nat[z["col"]], w)
                minw[z["col"]] = max(minw[z["col"]], wmin)
        gewaehlt = (pt, nat, minw)
        if sum(nat) <= breite:
            break
    pt, nat, minw = gewaehlt
    if rechenweg:
        spalten = [0.34 * breite, 0.41 * breite, 0.25 * breite]
    elif sum(nat) <= breite:
        extra = (breite - sum(nat)) / ncol if ncol > 2 else 0.0           # Zahlentabellen füllen die Breite
        spalten = [w + extra for w in nat]
    elif ncol == 2:                                  # Liste „Name | Wert“: Name bleibt in einer Zeile, Wert bricht um
        w0 = min(nat[0], 0.62 * breite)
        spalten = [w0, breite - w0]
    else:
        spielraum = sum(nat) - sum(minw)
        f = max(0.0, min(1.0, (breite - sum(minw)) / spielraum)) if spielraum > 0 else 0.0
        spalten = [m + (n - m) * f for n, m in zip(nat, minw)]
        s = sum(spalten)
        if s > breite:
            spalten = [w * breite / s for w in spalten]

    daten = [[""] * ncol for _ in reihen]
    cmds = [("VALIGN", (0, 0), (-1, -1), "TOP" if rechenweg else "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
    kopfzeilen, noch_kopf = 0, True
    for r, reihe in enumerate(reihen):
        if noch_kopf and reihe and all(z["th"] for z in reihe):
            kopfzeilen += 1
        else:
            noch_kopf = False
        if len(reihe) == 1 and reihe[0]["span"] == ncol and "border-bottom" in reihe[0]["st"] and ncol > 1 \
                and not reihe[0]["th"]:
            cmds.append(("TOPPADDING", (0, r), (-1, r), 9))             # Zwischenüberschrift in Listen
            cmds.append(("NOSPLIT", (0, r), (-1, min(r + 2, len(reihen) - 1))))   # Überschrift nie allein am Seitenende
        for z in reihe:
            st = z["st"]
            color = _farbe(st.get("color", "")) or TINTE
            align = _ALIGN.get(st.get("text-align", "left"), TA_LEFT)
            daten[r][z["col"]] = Paragraph(z["markup"] or "&nbsp;",
                                           _ps(size=pt, bold=z["fett"], color=color, align=align, nach=0))
            c0, c1 = z["col"], z["col"] + z["span"] - 1
            if z["span"] > 1:
                cmds.append(("SPAN", (c0, r), (c1, r)))
            bg = _farbe(st.get("background", ""))
            if bg:
                cmds.append(("BACKGROUND", (c0, r), (c1, r), colors.HexColor(bg)))
            m = re.search(r"border-bottom:\s*([\d.]+)px\s+solid\s+(#[0-9a-fA-F]{3,6})", st_roh(z))
            if m:
                cmds.append(("LINEBELOW", (c0, r), (c1, r), float(m.group(1)) * 0.75, colors.HexColor(m.group(2))))
    if "border" in tst:
        cmds.append(("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor(_farbe(tst.get("border", "")) or "#c9d3dd")))
    t = Table(daten, colWidths=spalten, repeatRows=kopfzeilen, hAlign="LEFT")
    t.setStyle(TableStyle(cmds))
    return [Spacer(1, 2), t, Spacer(1, 6)]


def st_roh(z):
    """Stil-Text der Zelle wieder als String (für border-bottom)."""
    return ";".join(f"{k}:{v}" for k, v in z["st"].items())


# ---------------------------------------------------------------------------------------------------------------
# Blöcke
# ---------------------------------------------------------------------------------------------------------------
def _blocks(kids, ctx):
    out, buf = [], []

    def flush():
        if buf:
            markup = _inline(buf, ctx["size"]).strip()
            if _klartext(markup).strip():
                out.append(_para(markup, size=ctx["size"], bold=ctx["bold"], color=ctx["color"]))
            buf.clear()

    for k in kids:
        if isinstance(k, str) or k.tag in _INLINE:
            buf.append(k)
        else:
            flush()
            out.extend(_block(k, ctx))
    flush()
    return out


def _block(node, ctx):
    tag, st = node.tag, _style(node)
    if tag in ("h1", "h2", "h3", "h4"):
        groesse = {"h1": 14.0, "h2": 12.5, "h3": 11.5, "h4": 9.5}[tag]
        p = _para(_inline(node.kids, groesse), size=groesse, bold=True, color=BLAU, vor=8 if tag == "h4" else 4,
                  nach=3)
        p.keepWithNext = True
        return [p]
    if tag == "table":
        return _tabelle(node, ctx)
    if tag in ("ul", "ol"):
        out, nr = [], 0
        for li in node.kids:
            if isinstance(li, _Node) and li.tag == "li":
                nr += 1
                out.append(Paragraph(_inline(li.kids, ctx["size"]),
                                     _ps(size=ctx["size"], color=ctx["color"], einzug=14, nach=2),
                                     bulletText=f"{nr}." if tag == "ol" else "•"))
        return out
    if tag == "p":
        c2 = _ctx_aus_stil(ctx, st)
        return [_para(_inline(node.kids, c2["size"]), size=c2["size"], bold=c2["bold"], color=c2["color"])]
    if tag == "div":
        bg = _farbe(st.get("background", ""))
        if bg and "border" in st:                                       # farbiger Statuskasten
            c2 = _ctx_aus_stil(ctx, st)
            p = Paragraph(_inline(node.kids, c2["size"]),
                          _ps(size=c2["size"], bold=True, color=_farbe(st.get("color", "")) or TINTE, nach=0))
            t = Table([[p]], colWidths=[ctx["breite"]])
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)),
                ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor(_farbe(st.get("border", "")) or bg)),
                ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
            return [Spacer(1, 3), t, Spacer(1, 4)]
        return _blocks(node.kids, _ctx_aus_stil(ctx, st))
    return _blocks(node.kids, ctx)


def _ctx_aus_stil(ctx, st):
    c2 = dict(ctx)
    e = _em(st.get("font-size", ""))
    if e:
        c2["size"] = ctx["size"] * e
    f = _farbe(st.get("color", ""))
    if f:
        c2["color"] = f
    if st.get("font-weight", "") in ("bold", "600", "700"):
        c2["bold"] = True
    return c2


def _html(text, breite, size=9.0):
    _fonts()
    ctx = dict(size=size, color=TINTE, bold=False, breite=breite)
    return _blocks(_baum(text).kids, ctx)


# ---------------------------------------------------------------------------------------------------------------
# Seiten mit Fußzeile "Seite x von y"
# ---------------------------------------------------------------------------------------------------------------
class _Seiten(canvas.Canvas):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._zustaende = []

    def showPage(self):
        self._zustaende.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        n = len(self._zustaende)
        for z in self._zustaende:
            self.__dict__.update(z)
            self._fuss(n)
            super().showPage()
        super().save()

    def _fuss(self, n):
        b, _ = self._pagesize
        self.setStrokeColor(colors.HexColor("#bbbbbb"))
        self.setLineWidth(0.4)
        self.line(16 * mm, 13 * mm, b - 16 * mm, 13 * mm)
        self.setFont("DV", 7.5)
        self.setFillColor(colors.HexColor(GRAU))
        self.drawString(16 * mm, 9 * mm, PROGRAMM)
        self.drawRightString(b - 16 * mm, 9 * mm, f"Seite {self._pageNumber} von {n}")


def _jetzt():
    try:
        from zoneinfo import ZoneInfo
        d = datetime.now(ZoneInfo("Europe/Berlin"))
    except Exception:
        d = datetime.now()
    return d.strftime("%d.%m.%Y, %H:%M Uhr")


def pdf_bericht(titel, untertitel="", teile=(), notizen=(), querformat=False):
    """Erzeugt das PDF und gibt es als bytes zurück."""
    _fonts()
    seite = landscape(A4) if querformat else A4
    rand = 16 * mm
    breite = seite[0] - 2 * rand
    hoehe = seite[1] - 18 * mm - 16 * mm
    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=seite, leftMargin=rand, rightMargin=rand, topMargin=18 * mm,
                          bottomMargin=16 * mm, title=titel, author="Berechnungsprogramm Betonstützen")
    frame = Frame(rand, 16 * mm, breite, hoehe, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate(id="seite", frames=[frame])])

    story = [_para(_text(titel), size=16, bold=True, color=BLAU, nach=2)]
    if untertitel:
        story.append(_para(_text(untertitel), size=10, color=GRAU, nach=2))
    story.append(_para(f"Erstellt am {_jetzt()}", size=8, color=GRAU, nach=4))
    story.append(HRFlowable(width="100%", thickness=0.8, color=colors.HexColor(BLAU), spaceAfter=6))
    for n in notizen:
        story.extend(_html(n, breite, size=8.5))
    if notizen:
        story.append(Spacer(1, 4))
    for teil in teile:
        if isinstance(teil, str) and teil.strip() == "<pagebreak>":      # Seitenumbruch zwischen mehreren Berechnungen
            story.append(PageBreak())
        elif isinstance(teil, (bytes, bytearray)):
            bw, bh = ImageReader(io.BytesIO(teil)).getSize()
            w = min(breite, 165 * mm)
            h = w * bh / bw
            if h > hoehe * 0.9:
                w, h = w * hoehe * 0.9 / h, hoehe * 0.9
            story.append(Spacer(1, 4))
            story.append(Image(io.BytesIO(teil), width=w, height=h, hAlign="LEFT"))
            story.append(Spacer(1, 4))
        else:
            story.extend(_html(teil, breite))
    doc.build(story, canvasmaker=_Seiten)
    return buf.getvalue()


# ---------------------------------------------------------------------------------------------------------------
# Hilfen für den Vergleich bewehrt <-> unbewehrt (Tabelle als HTML, Balkendiagramm als PNG)
# ---------------------------------------------------------------------------------------------------------------
def vergleich_html(df):
    from nennkruemmung_stuetze import _html_tabelle, fmt
    kopf = ["Fall", "λ", "N<sub>Rd</sub> unbewehrt [kN]", "N<sub>Rd</sub> bewehrt [kN]", "Zuwachs [kN]",
            "Zuwachs [%]", "Faktor bew./unbew.", "maßgebend (bewehrt)"]
    zeilen = []
    for _, r in df.iterrows():
        zeilen.append([r["Fall"], fmt(r["λ"], 1), fmt(r["N_Rd unbewehrt [kN]"], 1), fmt(r["N_Rd bewehrt [kN]"], 1),
                       f"{r['Zuwachs [kN]']:+.1f}".replace(".", ","), f"{r['Zuwachs [%]']:+.0f} %",
                       fmt(r["Faktor bew./unbew."], 2), str(r["maßgebend (bewehrt)"])])
    return ('<h3>Vergleich bewehrte ↔ unbewehrte Stütze</h3>'
            + _html_tabelle(kopf, zeilen, links=(0, 7)))


def _fall_text(fall):
    """'25×25, e0 = 2.5 cm' -> '25 × 25 cm\\n$e_0$ = 2,5 cm' (zwei Zeilen, Dezimalkomma, e0 tiefgestellt)."""
    m = re.match(r"\s*([\d.,]+)×([\d.,]+),\s*(.*)", str(fall))
    if not m:
        return str(fall)
    b, h, rest = m.groups()
    mz = re.search(r"e0\s*=\s*([\d.,]+)", rest)
    if mz:
        rest = f"$e_0$ = {float(mz.group(1).replace(',', '.')):.1f}".replace(".", ",") + " cm"
    return f"{b} × {h} cm\n{rest}"


def balken_fig(df):
    """Balkendiagramm N_Rd unbewehrt / bewehrt je Fall für die Arbeit (A4, Textbreite 16 cm, Schrift 10 pt)."""
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.ticker import FuncFormatter
    faelle = [_fall_text(f) for f in df["Fall"]]
    x = np.arange(len(faelle))
    w = 0.38
    rc = {"font.family": "STIXGeneral", "mathtext.fontset": "stix", "font.size": 10,
          "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": TINTE,
          "xtick.color": TINTE, "ytick.color": TINTE, "axes.labelcolor": TINTE, "text.color": TINTE}
    with plt.rc_context(rc):
        fig, ax = plt.subplots(figsize=(6.3, 4.0))                    # 16 × 10 cm: Schrift im PDF wie im Text
        unb, bew = df["N_Rd unbewehrt [kN]"], df["N_Rd bewehrt [kN]"]
        b1 = ax.bar(x - w / 2, unb, w, color=FARBE_UNB, label="unbewehrt")
        b2 = ax.bar(x + w / 2, bew, w, color=FARBE_BEW, label="bewehrt")
        for balken in (b1, b2):
            ax.bar_label(balken, labels=[f"{v.get_height():.0f}" for v in balken], fontsize=8.5, padding=2)
        ax.set_xticks(x)
        ax.set_xticklabels(faelle, fontsize=9)
        ax.tick_params(axis="x", length=0)
        ax.set_ylabel("Tragfähigkeit $N_{Rd}$ in kN")
        ax.set_ylim(0, max(bew.max(), unb.max()) * 1.12)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{v:.0f}"))   # 1400 statt 1,400
        ax.legend(frameon=False, loc="upper left", ncol=2)
        ax.grid(True, axis="y", color="#dddddd", lw=0.6)
        ax.set_axisbelow(True)
        fig.tight_layout()
    return fig


def balken_png(df, dpi=300):
    """Balkendiagramm als PNG (bytes)."""
    import matplotlib.pyplot as plt
    fig = balken_fig(df)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def balken_pdf(df):
    """Balkendiagramm als PDF (bytes), Vektorgrafik für LaTeX (\\includegraphics)."""
    import matplotlib.pyplot as plt
    fig = balken_fig(df)
    buf = io.BytesIO()
    fig.savefig(buf, format="pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()
