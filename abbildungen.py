"""N–M-Interaktionsdiagramm der bewehrten Stütze mit Lastpunkt (matplotlib).

Das Bild gehört zu den aktuellen Eingaben und wird nach „Berechnen" unter dem Ergebnis gezeigt.
"""
import io
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import nennkruemmung_stuetze as nk

BLAU = "#2A6BD1"      # Beton / Widerstand
ORANGE = "#D4571F"    # Stahl / Einwirkung
GRUEN = "#2E8B57"
ROT = "#C0392B"
TINTE = "#222222"
GRAU = "#666666"
GITTER = "#DDDDDD"

_RC = {"font.family": "STIXGeneral", "mathtext.fontset": "stix", "font.size": 9,
       "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": GRAU,
       "xtick.color": TINTE, "ytick.color": TINTE, "axes.labelcolor": TINTE, "text.color": TINTE}
MINUS = "−"


def K(v, d=1):
    """Zahl mit Dezimalkomma und echtem Minuszeichen."""
    t = f"{v:.{d}f}"
    if float(t) == 0:
        t = t.lstrip("-")
    return t.replace(".", ",").replace("-", MINUS)


def _png(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


# =============================================================================
# N–M-Kurve mit Lastpunkt (bewehrt)
# =============================================================================
def _mrd_kurve(S, As):
    pts = []
    m0 = nk.m_rd(S, As, 0.0)
    if m0 is not None:
        pts.append((m0 / 1e6, 0.0))
    x = 5.0
    while x < 80000.0:
        N, M = nk.querschnitt(S, As, x)
        if N > 0:
            pts.append((M / 1e6, N / 1e3))
        x *= 1.012
    pts.append((0.0, nk.n_zentrisch(S, As) / 1e3))
    return np.array(pts)


def fig_nm(E, kurve=None):
    S, As = E.S, E.As_gew
    if kurve is None:
        kurve = _mrd_kurve(S, As)
    N0 = E.N0 / 1e3
    Ns = np.linspace(0.0, N0 * 0.999, 90)
    med = np.array([(N * nk.nennkruemmung(S, As, N * 1e3).e_tot / 1e3, N) for N in Ns])   # N [kN] * e_tot [mm] / 1000 -> kNm
    n_bieg = E.N_Rd_biegung / 1e3
    m_bieg = (nk.m_rd(S, As, E.N_Rd_biegung) or 0.0) / 1e6
    n_ed = E.N_Ed / 1e3
    m_ed = E.Med_Ned / 1e6
    ok = n_ed <= n_bieg * 1.0001
    with plt.rc_context(_RC):
        fig, ax = plt.subplots(figsize=(6.2, 4.6))
        ax.fill(np.r_[kurve[:, 0], 0.0], np.r_[kurve[:, 1], 0.0], color=BLAU, alpha=0.07, lw=0)
        ax.plot(kurve[:, 0], kurve[:, 1], color=BLAU, lw=2.0, label="Querschnittswiderstand $M_{Rd}(N)$")
        ax.plot(med[:, 0], med[:, 1], color=ORANGE, lw=1.8, ls=(0, (5, 1.6)),
                label="Einwirkung $M_{Ed}(N) = N \\cdot e_{tot}$ (Nennkrümmung)")
        ax.plot([m_bieg], [n_bieg], "D", color="white", mec=TINTE, mew=1.6, ms=7, zorder=5, clip_on=False,
                label=f"$N_{{Rd}}$ aus Biegung = {K(n_bieg, 1)} kN")
        farbe = GRUEN if ok else ROT
        ax.plot([m_ed], [n_ed], "o", color=farbe, mec="white", mew=0.8, ms=8, zorder=6, clip_on=False,
                label=f"Lastpunkt $N_{{Ed}}$ = {K(n_ed, 1)} kN, $M_{{Ed}}$ = {K(m_ed, 1)} kNm")
        ax.set_xlim(0, max(kurve[:, 0].max(), m_ed) * 1.12)
        ax.set_ylim(0, max(N0, n_ed) * 1.08)
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, p: K(v, 0)))
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, p: K(v, 0)))
        ax.set_xlabel("Biegemoment $M$ in kNm")
        ax.set_ylabel("Normalkraft $N$ in kN")
        ax.grid(True, color=GITTER, lw=0.6)
        ax.set_axisbelow(True)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), frameon=False, fontsize=8)
        ax.set_title("$N$–$M$-Interaktion der bewehrten Stütze", fontsize=9.5, loc="left")
        return fig


def png_nm(E, kurve=None):
    """N–M-Diagramm als PNG (bytes), z. B. für das PDF."""
    return _png(fig_nm(E, kurve))


# =============================================================================
# Streamlit-Anzeige
# =============================================================================
def _zeige(st, fig_fn, *args, breite=None):
    try:
        kw = {} if breite is None else {"width": breite}        # Pixel; wird bei schmalem Fenster automatisch begrenzt
        st.image(_png(fig_fn(*args)), **kw)
    except Exception as ex:                          # eine Abbildung darf die Berechnung nie stören
        st.warning(f"Abbildung nicht möglich: {ex}")


def erlaeuterung(E, kurve):
    """Erklärtext zum Diagramm (HTML) mit den Zahlen der aktuellen Berechnung."""
    S, As = E.S, E.As_gew
    i_max = int(np.argmax(kurve[:, 0]))
    m_max, n_m_max = kurve[i_max, 0], kurve[i_max, 1]
    sig_s0 = min(S.fyd, nk.ES * nk.EPS_C2)
    n0 = E.N0 / 1e3
    m0 = nk.m_rd(S, As, 0.0)
    n_ed, m_ed = E.N_Ed / 1e3, E.Med_Ned / 1e6
    if E.Mrd_Ned is not None:
        m_rd_ned = E.Mrd_Ned / 1e6
        bei_last = (f"N<sub>Ed</sub> = {K(n_ed, 1)} kN: Der Querschnitt kann M<sub>Rd</sub> = "
                    f"<b>{K(m_rd_ned, 1)} kNm</b> aufnehmen. Die Einwirkung ist M<sub>Ed</sub> = {K(m_ed, 1)} kNm "
                    f"(Ausnutzung {K(100 * m_ed / m_rd_ned, 0)} %).")
    else:
        bei_last = (f"N<sub>Ed</sub> = {K(n_ed, 1)} kN liegt über der zentrischen "
                    f"Tragfähigkeit N<sub>0</sub>. Dafür gibt es kein M<sub>Rd</sub>, der Querschnitt reicht nicht.")
    masse = (f"Kreis D = {K(S.h / 10, 0)} cm" if getattr(S, "kreis", False)
             else f"Maße {K(S.b / 10, 0)} × {K(S.h / 10, 0)} cm")
    return f"""
<div style="font-size:0.93em;line-height:1.5;">
<p><b>Blaue Kurve: Querschnittswiderstand M<sub>Rd</sub>(N)</b><br>
Sie zeigt das <b>größte Biegemoment, das der Querschnitt bei einer bestimmten Normalkraft N noch aufnehmen kann</b>.
Sie hängt nur vom Querschnitt ab, nicht von der Stützenlänge: {masse},
Beton mit f<sub>cd</sub> = {K(S.fcd, 2)} N/mm², Bewehrung {E.n_st} Ø {E.d_l}
(A<sub>s</sub> = {K(As / 100, 2)} cm², f<sub>yd</sub> = {K(S.fyd, 1)} N/mm², Achsabstand d<sub>1</sub> = {K(S.d1, 0)} mm).</p>

<p><b>So entsteht ein Punkt der Kurve:</b></p>
<ol style="margin-top:0;">
<li>Man wählt eine Höhe x der Druckzone (Abstand der Nulllinie vom gedrückten Rand).</li>
<li>Daraus folgt die Dehnung über den Querschnitt: am gedrückten Rand 3,5 ‰ (Bruchstauchung des Betons),
nach innen nimmt sie linear bis zur Nulllinie auf 0 ab. Bei x &gt; h dreht sich die Dehnungsebene um einen Punkt
mit 2 ‰ bei 3/7 · h.</li>
<li>Aus den Dehnungen folgen die Spannungen: Beton nach dem Parabel-Rechteck-Diagramm (höchstens f<sub>cd</sub>),
Stahl elastisch-plastisch (höchstens f<sub>yd</sub>).</li>
<li>Spannung × Fläche ergibt die Kräfte. Alle Kräfte zusammen sind <b>N</b>. Alle Kräfte mal ihr Hebelarm zur
Querschnittsmitte zusammen sind <b>M<sub>Rd</sub></b>.</li>
</ol>
<p>Dann wählt man ein anderes x und erhält den nächsten Punkt. Alle Punkte zusammen sind die Kurve.</p>

<p><b>Besondere Punkte der Kurve:</b></p>
<ul style="margin-top:0;">
<li><b>Oben (M = 0):</b> zentrischer Druck, N<sub>0</sub> = A<sub>c</sub> · f<sub>cd</sub> + A<sub>s</sub> · σ<sub>s</sub>
= <b>{K(n0, 1)} kN</b> (Stahl bei 2 ‰, σ<sub>s</sub> = {K(sig_s0, 0)} N/mm²).</li>
<li><b>Unten (N = 0):</b> reine Biegung, M<sub>Rd</sub> = <b>{K((m0 or 0) / 1e6, 1)} kNm</b>.</li>
<li><b>Ganz rechts:</b> das größte Moment, M<sub>Rd,max</sub> = <b>{K(m_max, 1)} kNm</b> bei N ≈ {K(n_m_max, 0)} kN.
Das ist etwa der Balance-Punkt, bei dem Beton und Stahl gleichzeitig ihre Grenze erreichen.</li>
</ul>

<p><b>Bei deiner Last:</b> {bei_last}</p>

<p><b>Orange Kurve: Einwirkung M<sub>Ed</sub>(N) = N · e<sub>tot</sub></b><br>
Sie zeigt das Moment, das bei der jeweiligen Normalkraft wirklich entsteht (Nennkrümmungsverfahren, mit Imperfektion und
Verformung II. Ordnung). Sie hängt auch von der Stützenlänge ab. Wo sie die blaue Kurve schneidet, liegt N<sub>Rd</sub>.
Ein Knick oder Sprung entsteht dort, wo die Theorie II. Ordnung nötig wird (λ &gt; λ<sub>lim</sub>).</p>

<p><b>Merksatz:</b> Der Lastpunkt muss <b>innerhalb der blauen Kurve</b> liegen, dann gilt M<sub>Ed</sub> ≤ M<sub>Rd</sub> und
der Nachweis ist erfüllt.</p>
</div>
"""


def zeige_bewehrt(st, E):
    with st.expander("📐 N–M-Diagramm der Stütze", expanded=True):
        try:
            kurve = _mrd_kurve(E.S, E.As_gew)
        except Exception as ex:
            st.warning(f"Abbildung nicht möglich: {ex}")
            return
        _zeige(st, fig_nm, E, kurve, breite=760)
        try:
            st.markdown(erlaeuterung(E, kurve), unsafe_allow_html=True)
        except Exception as ex:
            st.warning(f"Erläuterung nicht möglich: {ex}")


# =============================================================================
# Zeichnung: System, Normalkraft, Momente, Querschnitt
# =============================================================================
from matplotlib.patches import Rectangle, Circle, PathPatch, Polygon     # noqa: E402
from matplotlib.path import Path                                         # noqa: E402
from matplotlib.lines import Line2D                                      # noqa: E402

BLASS_BLAU = "#DCE6F7"
BLASS_GRAU = "#E6E6E6"
# Farben der Schnittgrößen: je Größe eine eigene Farbe
C_N = "#8E44AD"       # Normalkraft N_Ed und Drucklinie (violett)
C_M0 = "#D9690A"      # Moment M0Ed, Theorie I. Ordnung (orange)
C_M2 = "#2A6BD1"      # Zusatzmoment M2, Theorie II. Ordnung (blau)
F_N = "#EADCF2"       # helle Fläche zu N
F_M0 = "#FBE0C8"      # helle Fläche zu M0Ed
F_M2 = "#D5E3F8"      # helle Fläche zu M2
_FS = 7.5


def _pf(ax, p, q, farbe=TINTE, lw=0.9, stil="<->", ms=6):
    """Pfeil oder Maßlinie von p nach q."""
    ax.annotate("", xy=q, xytext=p, annotation_clip=False,
                arrowprops=dict(arrowstyle=stil, color=farbe, lw=lw, shrinkA=0, shrinkB=0, mutation_scale=ms))


def _achsen(fig, x0, breite, hoehe, unten):
    """Zeichenfläche mit festen Maßen in Zoll (ohne Rahmen)."""
    fw, fh = fig.get_size_inches()
    ax = fig.add_axes([x0 / fw, unten / fh, breite / fw, hoehe / fh])
    ax.axis("off")
    return ax


def _fenster(ax, xmin, xmax, ymin, ymax, w, h):
    """Gleicher Maßstab in x und y: Das Fenster wird um den Inhalt so aufgezogen, dass es zur Fläche w : h passt."""
    cx, cy = (xmin + xmax) / 2.0, (ymin + ymax) / 2.0
    bx, by = xmax - xmin, ymax - ymin
    if bx / by > w / h:
        by = bx * h / w
    else:
        bx = by * w / h
    ax.set_xlim(cx - bx / 2.0, cx + bx / 2.0)
    ax.set_ylim(cy - by / 2.0, cy + by / 2.0)


def _daten_bew(E):
    S, k = E.S, E.kru
    stab = dict(n=E.n_st, d=E.d_l, bue=E.d_bue, d1=S.d1) if (E.n_st and E.d_l) else None
    hinweis = "" if k.theorie2 else "Theorie II. Ordnung nicht nötig ($\\lambda \\leq \\lambda_{lim}$)"
    system = getattr(S, "system", 2)
    return dict(b=S.b, h=S.h, l0=S.l0, N=E.N_Ed / 1e3, e0=S.e0, e_i=k.e_i, e_fuss=k.e_fuss, e_kopf=k.e_kopf,
                e2=k.e2, xi=k.xi_krit, stab=stab, hinweis=hinweis, kreis=getattr(S, "kreis", False),
                system=system, L=S.l0 / nk.EULER[system]["beta"])


def _daten_unb(r):
    # Abschnitt 14.4.5.2: e_tot = e0 + e_i wird über die ganze Stützenhöhe konstant angesetzt (Theorie II. Ordnung steckt in Φ)
    e_i = r["l0"] * 1000.0 / 400.0
    system = r.get("system", 2)
    return dict(b=r["b"] * 10.0, h=r["h"] * 10.0, l0=r["l0"] * 1000.0, N=r["N_Ed"], e0=r["e0"] * 10.0, e_i=e_i,
                e_fuss=r["e0"] * 10.0 + e_i, e_kopf=r["e0"] * 10.0 + e_i, e2=0.0, xi=1.0, stab=None,
                hinweis="Theorie II. Ordnung: im Beiwert $\\Phi$ erfasst",
                system=system, L=r["l0"] * 1000.0 / nk.EULER[system]["beta"])


def _krit_xi(d):
    """Lage des maßgebenden Schnitts (0 = Fuß, 1 = Kopf); None, wenn er am Rand liegt oder Theorie II. Ordnung entfällt."""
    xk = d["xi"]
    return xk if (d["e2"] > 1e-9 and 0.02 < xk < 0.98) else None


def _krit_linie(ax, d, x0, x1):
    xk = _krit_xi(d)
    if xk is not None:
        ax.plot([x0, x1], [xk * d.get("L", d["l0"]) / 1000.0] * 2, color=TINTE, lw=0.9, ls=(0, (5, 3)), zorder=2)


# ---- System ------------------------------------------------------------------------------------------------------
def _einspannung(ax, y, u, oben=False):
    """Eingespanntes Lager: dicke Linie mit Schraffur (unten) bzw. darüber (oben)."""
    s = 1.0 if oben else -1.0
    ax.plot([-0.9 * u, 0.9 * u], [y, y], color=TINTE, lw=1.6, zorder=4)
    for xh in np.linspace(-0.7 * u, 0.9 * u, 6):
        ax.plot([xh, xh - 0.3 * u], [y, y + s * 0.35 * u], color=TINTE, lw=0.7)


def _system(ax, d, ymin, ymax, w, h):
    system = d.get("system", 2)
    L = d.get("L", d["l0"]) / 1000.0
    u = 0.1 * L
    e0 = d["e0"]
    ax.set_ylim(ymin, ymax)
    xr = (ymax - ymin) * w / h
    xc = -0.45 * u
    ax.set_xlim(xc - xr / 2.0, xc + xr / 2.0)
    # Stütze
    ax.plot([0, 0], [0, L], color=TINTE, lw=3.2, solid_capstyle="butt", zorder=3)
    if system == 2:
        # Fuß: Festlager
        ax.add_patch(Polygon([(0, 0), (-0.45 * u, -0.8 * u), (0.45 * u, -0.8 * u)], closed=True,
                             fc="white", ec=TINTE, lw=1.1, zorder=4))
        ax.plot([-0.9 * u, 0.9 * u], [-0.8 * u, -0.8 * u], color=TINTE, lw=1.1)
        for xh in np.linspace(-0.7 * u, 0.9 * u, 6):
            ax.plot([xh, xh - 0.3 * u], [-0.8 * u, -1.15 * u], color=TINTE, lw=0.7)
        ax.add_patch(Circle((0, 0), 0.14 * u, fc="white", ec=TINTE, lw=1.0, zorder=5))
    else:
        _einspannung(ax, 0.0, u)                          # Fuß eingespannt
    if system in (2, 3):
        # Kopf: Gelenk und seitlich gehaltenes Loslager (Dreieck mit Auflagerlinie, wie in der Skizze der Euler-Fälle)
        ax.add_patch(Circle((0, L), 0.14 * u, fc="white", ec=TINTE, lw=1.0, zorder=5))
        ax.add_patch(Polygon([(0.14 * u, L), (0.95 * u, L + 0.45 * u), (0.95 * u, L - 0.45 * u)], closed=True,
                             fc="white", ec=TINTE, lw=1.1, zorder=4))
        ax.plot([1.25 * u, 1.25 * u], [L - 0.8 * u, L + 0.8 * u], color=TINTE, lw=1.3)
    elif system == 4:
        # Kopf: verdrehungsfrei eingespannt, seitlich gehalten (Einspannung neben der Stütze)
        ax.add_patch(Rectangle((0.0, L - 0.25 * u), 1.25 * u, 0.5 * u, fc=GRAU, ec=TINTE, lw=1.0, zorder=4))
        ax.plot([1.25 * u, 1.25 * u], [L - 0.8 * u, L + 0.8 * u], color=TINTE, lw=1.6)
        for yh in np.linspace(L - 0.7 * u, L + 0.8 * u, 6):
            ax.plot([1.25 * u, 1.6 * u], [yh, yh - 0.3 * u], color=TINTE, lw=0.7)
    # Last mit Ausmitte
    xn = -1.5 * u if e0 > 0 else 0.0
    ax.plot([min(xn, 0.0) - 0.35 * u, 0.35 * u], [L + 0.2 * u, L + 0.2 * u], color=TINTE, lw=2.2, solid_capstyle="butt")
    _pf(ax, (xn, L + 2.4 * u), (xn, L + 0.26 * u), farbe=C_N, lw=1.6, stil="-|>", ms=9)
    ax.text(xn, L + 2.55 * u, f"$N_{{Ed}}$ = {K(d['N'], 1)} kN", color=C_N, ha="center", va="bottom", fontsize=_FS + 0.5)
    if e0 > 0:
        ax.plot([0, 0], [L + 0.3 * u, L + 1.4 * u], color=GRAU, lw=0.8, ls=(0, (4, 2)))
        _pf(ax, (xn, L + 1.15 * u), (0, L + 1.15 * u))
        ax.text(0.2 * u, L + 1.15 * u, f"$e_0$ = {K(e0, 0)} mm", ha="left", va="center", fontsize=_FS)
    # Knicklänge
    xl = -2.5 * u
    _krit_linie(ax, d, xl + 0.3 * u, ax.get_xlim()[1])
    xk = _krit_xi(d)
    if xk is not None:
        # Maßlinie x: vom Fuß bis zum maßgebenden Schnitt
        yk, xm = xk * L, 1.45 * u
        ax.plot([0.2 * u, xm + 0.2 * u], [0.0, 0.0], color=GRAU, lw=0.6)
        _pf(ax, (xm, 0.0), (xm, yk))
        for y in (0.0, yk):
            ax.plot([xm - 0.15 * u, xm + 0.15 * u], [y, y], color=TINTE, lw=0.8)
        ax.text(xm + 0.35 * u, yk / 2.0, f"$x$ = {K(yk, 2)} m", rotation=90, ha="center", va="center",
                fontsize=_FS + 0.5)
    _pf(ax, (xl, 0), (xl, L))
    for y in (0.0, L):
        ax.plot([xl - 0.15 * u, xl + 0.15 * u], [y, y], color=TINTE, lw=0.8)
    sy = nk.EULER[system]
    if system == 2:
        ax.text(xl - 0.35 * u, L / 2.0, f"$l_0$ = {K(L, 2)} m", rotation=90, ha="center", va="center",
                fontsize=_FS + 0.5)
        unter = "Eulerfall 2\nbeidseitig gelenkig gelagert"
    else:
        ax.text(xl - 0.35 * u, L / 2.0, f"$l$ = {K(L, 2)} m", rotation=90, ha="center", va="center",
                fontsize=_FS + 0.5)
        unter = f"Eulerfall {system}, {sy['lager']}\n$l_0$ = {K(sy['beta'], 1)}$\\cdot l$ = {K(d['l0'] / 1000.0, 2)} m"
    # Imperfektion
    ax.text(xc, -1.5 * u, unter, ha="center", va="top", fontsize=_FS, color=TINTE, linespacing=1.3)
    ax.text(xc, -3.1 * u, f"Imperfektion\n$e_i$ = $l_0$/400 = {K(d['e_i'], 2)} mm", ha="center", va="top",
            fontsize=_FS, color=GRAU, linespacing=1.3)


# ---- Normalkraft -------------------------------------------------------------------------------------------------
def _nlinie(ax, d, ymin, ymax):
    L = d.get("L", d["l0"]) / 1000.0
    ax.set_ylim(ymin, ymax)
    ax.set_xlim(-0.12, 1.0)
    ax.add_patch(Rectangle((0, 0), 0.78, L, fc=F_N, ec=C_N, lw=1.2))
    _krit_linie(ax, d, 0.0, 0.78)
    ax.plot([0, 0], [0, L], color=TINTE, lw=3.2, solid_capstyle="butt", zorder=4)
    ax.text(0.39, L / 2.0, f"$N_{{Ed}}$\n{MINUS}{K(d['N'], 1)} kN", ha="center", va="center", fontsize=_FS + 0.5,
            linespacing=1.4, color=C_N, bbox=dict(fc=F_N, ec="none", pad=2.0))
    ax.text(0.39, L * 0.12, "Druck", ha="center", va="center", fontsize=_FS, color=GRAU)


# ---- Momente -----------------------------------------------------------------------------------------------------
def _mlinie(ax, d, ymin, ymax):
    system = d.get("system", 2)
    L = d.get("L", d["l0"]) / 1000.0
    N, e2, xik, ef, ek = d["N"], d["e2"], d["xi"], d["e_fuss"], d["e_kopf"]
    ys = np.linspace(0.0, L, 161)
    xi = ys / L
    m0 = N * (ef + (ek - ef) * xi) / 1e3
    if system == 2:
        m2 = N * e2 * np.sin(np.pi * xi) / 1e3
    else:
        m2 = N * e2 * np.array([nk.m2_form(system, float(x)) for x in xi]) / 1e3
    mt = m0 + m2
    xm = float(np.abs(mt).max()) or 1.0
    xneg = float(min(mt.min(), m0.min(), 0.0))
    ax.set_ylim(ymin, ymax)
    ax.set_xlim(min(-0.06 * xm, 1.25 * xneg), 2.3 * xm)
    ax.fill_betweenx(ys, 0, m0, color=F_M0, lw=0)
    if e2 > 1e-9:
        ax.fill_betweenx(ys, m0, mt, color=F_M2, lw=0)
    ax.plot(m0, ys, color=C_M0, lw=1.4)
    ax.plot(mt, ys, color=TINTE if e2 > 1e-9 else C_M0, lw=2.0)    # ohne M2 ist M0Ed das Gesamtmoment
    ax.plot([0, 0], [0, L], color=TINTE, lw=3.2, solid_capstyle="butt", zorder=4)
    for y in (0.0, L):
        ax.plot([0, 1.3 * xm], [y, y], color=GITTER, lw=0.6, ls=":", zorder=0)

    def werte(x):
        a = N * (ef + (ek - ef) * x) / 1e3
        if system in (3, 4) and x == 0.0:          # Fuß: Imperfektion zur anderen Seite (Gl. O.13)
            a -= N * 2.0 * d["e_i"] / 1e3
        b = N * e2 * (math.sin(math.pi * x) if system == 2 else nk.m2_form(system, x)) / 1e3
        if system in (3, 4) and x == 1.0:          # Kopf: M02 ohne M2 (Gl. O.13)
            b = 0.0
        return a, b

    xk = _krit_xi(d)
    if xk is not None:
        _krit_linie(ax, d, 0.0, sum(werte(xk)))

    def marke(x, text, farbe=TINTE):
        a, b = werte(x)
        ax.plot([a + b], [x * L], "o", color=farbe, ms=3.5, zorder=6)
        x_linie = N * (ef + (ek - ef) * x) / 1e3          # Lage der gezeichneten Linie M0Ed (Text rechts davon)
        ax.text(max(a + b, 0.0, x_linie) + 0.07 * xm, x * L, text, ha="left", va="center", fontsize=_FS,
                linespacing=1.35, color=farbe)

    def nur_m0(x):
        if system in (3, 4) and x == 0.0:
            a, b = werte(x)
            if e2 > 1e-9:
                return f"$|M_{{01}} - 0{{,}}5 M_2 - 2 N e_i|$\n= {K(abs(a + b), 2)} kNm"
            return f"$|M_{{01}} - 2 N e_i|$ = {K(abs(a), 2)} kNm"
        if system in (3, 4) and x == 1.0:
            return f"$M_{{02}}$ = {K(werte(x)[0], 2)} kNm"
        return f"$M_{{0Ed}}$ = {K(werte(x)[0], 2)} kNm"

    def mit_m2(x):
        a, b = werte(x)
        if system in (3, 4) and x in (0.0, 1.0):
            return nur_m0(x)
        zeichen = "+" if b >= 0 else MINUS
        return f"$M_{{Ed}}$ = {K(a + b, 2)} kNm\n($M_{{0Ed}}$ {K(a, 2)} {zeichen} $M_2$ {K(abs(b), 2)})"

    if e2 > 1e-9:
        if xik >= 0.88:
            marke(1.0 if xik >= 0.999 else xik, mit_m2(1.0 if xik >= 0.999 else xik))
        else:
            marke(1.0, nur_m0(1.0), C_M0)
        if 0.12 < xik < 0.88:
            marke(xik, mit_m2(xik))
        if xik <= 0.12:
            marke(0.0 if xik <= 0.001 else xik, mit_m2(0.0 if xik <= 0.001 else xik))
        else:
            marke(0.0, nur_m0(0.0), C_M0)
    else:
        if abs(ek - ef) < 1e-9:
            a = werte(0.5)[0]
            ax.plot([a], [L / 2.0], "o", color=C_M0, ms=3.5, zorder=6)
            ax.text(a + 0.07 * xm, L / 2.0, f"$M_{{0Ed}}$ = {K(a, 2)} kNm\n(über die Höhe konstant)",
                    ha="left", va="center", fontsize=_FS, linespacing=1.35, color=C_M0)
        else:
            marke(1.0, nur_m0(1.0), C_M0)
            marke(0.0, nur_m0(0.0), C_M0)
    if d.get("hinweis") and e2 <= 1e-9:
        ax.text(0.0, 0.085, d["hinweis"], transform=ax.transAxes, ha="left", va="bottom", fontsize=_FS - 0.5, color=GRAU)
    handles = [Rectangle((0, 0), 1, 1, fc=F_M0, ec=C_M0, lw=1.0)]
    namen = ["$M_{0Ed}$: Theorie I. Ordnung, mit $e_i$"]
    if e2 > 1e-9:
        handles.append(Rectangle((0, 0), 1, 1, fc=F_M2, ec=C_M2, lw=1.0))
        namen.append("$M_2$: Theorie II. Ordnung")
        handles.append(Rectangle((0, 0), 1, 1, fc="white", ec=TINTE, lw=1.2))
        namen.append("$M_{Ed}$ = $M_{0Ed}$ + $M_2$")
        if xk is not None:
            handles.append(Line2D([0], [0], color=TINTE, lw=0.9, ls=(0, (5, 3))))
            namen.append(f"Maßgebender Schnitt: $x$ = {K(xk * L, 2)} m vom Fuß ($\\xi$ = {K(xk, 2)})")
    ax.legend(handles, namen, loc="lower left", bbox_to_anchor=(-0.02, -0.01), frameon=False, fontsize=_FS - 0.5,
              handlelength=1.2, handleheight=0.8, borderpad=0.2, labelspacing=0.35)


# ---- Querschnitt -------------------------------------------------------------------------------------------------
def _querschnitt_kreis(ax, d, w, h):
    """Kreisquerschnitt: Draufsicht, Ausmitte waagerecht nach links wie im System."""
    D = d["h"]
    r = D / 2.0
    e0, stab = d["e0"], d["stab"]
    _fenster(ax, -0.14 * D, 1.42 * D, -0.66 * D, 1.32 * D, w, h)
    ax.add_patch(Circle((r, r), r, fc=BLASS_GRAU, ec=TINTE, lw=1.4, zorder=1))
    if stab:
        n, dl, bue, d1 = stab["n"], stab["d"], stab["bue"], stab["d1"]
        c = max(d1 - dl / 2.0 - bue, 0.0)
        ax.add_patch(Circle((r, r), r - c - bue / 2.0, fc="none", ec="#6A6A6A", lw=max(bue / D * 60, 1.0), zorder=2))
        r_s = r - d1
        for j in range(n):
            t = math.pi / n + 2.0 * math.pi * j / n
            ax.add_patch(Circle((r - r_s * math.cos(t), r + r_s * math.sin(t)), dl / 2.0, fc=TINTE, ec="white",
                                lw=0.5, zorder=3))
    ax.plot([r - 0.05 * D, r + 0.05 * D], [r, r], color=TINTE, lw=0.8, zorder=4)
    ax.plot([r, r], [r - 0.05 * D, r + 0.05 * D], color=TINTE, lw=0.8, zorder=4)
    ax.text(r + 0.07 * D, r - 0.01 * D, "SP", ha="left", va="center", fontsize=_FS - 0.5, color=GRAU)
    px = r - e0
    ax.plot([px], [r], "o", color=C_N, ms=5, zorder=6)
    ax.text(px, r + 0.08 * D, "$N_{Ed}$", color=C_N, ha="center", va="bottom", fontsize=_FS, zorder=6)
    if e0 > 0:
        _pf(ax, (px, r - 0.1 * D), (r, r - 0.1 * D), lw=0.8, ms=5)
        ax.text((px + r) / 2.0, r - 0.14 * D, "$e_0$", ha="center", va="top", fontsize=_FS)
    yd = -0.17 * D
    for x in (0.0, D):
        ax.plot([x, x], [r - 0.02 * D, yd - 0.03 * D], color=TINTE, lw=0.6)
    _pf(ax, (0, yd), (D, yd))
    ax.text(r, yd - 0.04 * D, f"D = {K(D / 10, 0)} cm", ha="center", va="top", fontsize=_FS)
    if stab:
        c = max(stab["d1"] - stab["d"] / 2.0 - stab["bue"], 0.0)
        text = (f"{stab['n']} Ø{stab['d']} auf dem Umfang, Bügel Ø{K(stab['bue'], 0)}\n"
                f"$c_{{nom}}$ = {K(c, 0)} mm, $d_1$ = {K(stab['d1'], 0)} mm")
    else:
        text = "unbewehrt"
    ax.text(r, -0.46 * D, text, ha="center", va="top", fontsize=_FS + 0.5, linespacing=1.35)


def _querschnitt(ax, d, w, h):
    """Draufsicht: waagerecht die Höhe h (Richtung der Ausmitte, links wie im System), senkrecht die Breite b."""
    if d.get("kreis"):
        return _querschnitt_kreis(ax, d, w, h)
    Hh, B = d["h"], d["b"]
    e0 = d["e0"]
    stab = d["stab"]
    _fenster(ax, -0.14 * Hh, 1.42 * Hh, -0.66 * B, 1.32 * B, w, h)
    ax.add_patch(Rectangle((0, 0), Hh, B, fc=BLASS_GRAU, ec=TINTE, lw=1.4, zorder=1))
    if stab:
        n, dl, bue, d1 = stab["n"], stab["d"], stab["bue"], stab["d1"]
        c = max(d1 - dl / 2.0 - bue, 0.0)
        ci = c + bue
        aussen = [(c, c), (Hh - c, c), (Hh - c, B - c), (c, B - c), (c, c)]
        innen = [(ci, ci), (ci, B - ci), (Hh - ci, B - ci), (Hh - ci, ci), (ci, ci)]
        cd = [Path.MOVETO, Path.LINETO, Path.LINETO, Path.LINETO, Path.CLOSEPOLY]
        ax.add_patch(PathPatch(Path(aussen + innen, cd + cd), fc="#6A6A6A", ec="none", zorder=2))
        ns = max(n // 2, 1)
        ys = np.linspace(d1, B - d1, ns) if ns > 1 else [B / 2.0]
        for x in (d1, Hh - d1):
            for y in ys:
                ax.add_patch(Circle((x, y), dl / 2.0, fc=TINTE, ec="white", lw=0.5, zorder=3))
    # Schwerpunkt und Lastangriff
    xs, ym = Hh / 2.0, B / 2.0
    ax.plot([xs - 0.05 * Hh, xs + 0.05 * Hh], [ym, ym], color=TINTE, lw=0.8, zorder=4)
    ax.plot([xs, xs], [ym - 0.05 * B, ym + 0.05 * B], color=TINTE, lw=0.8, zorder=4)
    ax.text(xs + 0.07 * Hh, ym - 0.01 * B, "SP", ha="left", va="center", fontsize=_FS - 0.5, color=GRAU)
    px = xs - e0
    ax.plot([px], [ym], "o", color=C_N, ms=5, zorder=6)
    ax.text(px, ym + 0.08 * B, "$N_{Ed}$", color=C_N, ha="center", va="bottom", fontsize=_FS, zorder=6)
    if e0 > 0:
        _pf(ax, (px, ym - 0.1 * B), (xs, ym - 0.1 * B), lw=0.8, ms=5)
        ax.text((px + xs) / 2.0, ym - 0.14 * B, "$e_0$", ha="center", va="top", fontsize=_FS)
    # Maße
    yd = -0.17 * B
    for x in (0.0, Hh):
        ax.plot([x, x], [-0.02 * B, yd - 0.03 * B], color=TINTE, lw=0.6)
    _pf(ax, (0, yd), (Hh, yd))
    ax.text(xs, yd - 0.04 * B, f"h = {K(Hh / 10, 0)} cm", ha="center", va="top", fontsize=_FS)
    xd = Hh + 0.17 * Hh
    for y in (0.0, B):
        ax.plot([Hh + 0.02 * Hh, xd + 0.03 * Hh], [y, y], color=TINTE, lw=0.6)
    _pf(ax, (xd, 0), (xd, B))
    ax.text(xd + 0.06 * Hh, B / 2.0, f"b = {K(B / 10, 0)} cm", rotation=90, ha="left", va="center", fontsize=_FS)
    if stab:
        yo = B + 0.14 * B
        for x in (0.0, stab["d1"]):
            ax.plot([x, x], [B + 0.02 * B, yo + 0.03 * B], color=TINTE, lw=0.6)
        _pf(ax, (0, yo), (stab["d1"], yo), lw=0.8, ms=5)
        ax.text(stab["d1"] + 0.04 * Hh, yo + 0.02 * B, f"$d_1$ = {K(stab['d1'], 0)} mm", ha="left", va="bottom",
                fontsize=_FS)
        c = max(stab["d1"] - stab["d"] / 2.0 - stab["bue"], 0.0)
        text = (f"{stab['n']} Ø{stab['d']}, Bügel Ø{K(stab['bue'], 0)}\n$c_{{nom}}$ = {K(c, 0)} mm")
    else:
        text = "unbewehrt"
    ax.text(xs, -0.46 * B, text, ha="center", va="top", fontsize=_FS + 0.5, linespacing=1.35)


# ---- Gesamtbild --------------------------------------------------------------------------------------------------
def _fig_system(d):
    L = d.get("L", d["l0"]) / 1000.0
    u = 0.1 * L
    ymin, ymax = -4.5 * u, L + 3.3 * u
    W = [1.35, 0.95, 2.5, 2.1]
    gap, links, unten, oben, H = 0.1, 0.06, 0.1, 0.42, 3.45
    fw = links + sum(W) + gap * (len(W) - 1) + 0.04
    titel = ["System", "Normalkraft", "Biegemoment", "Querschnitt (Draufsicht)"]
    with plt.rc_context(_RC):
        fig = plt.figure(figsize=(fw, unten + H + oben))
        x = links
        achsen = []
        for b in W:
            achsen.append(_achsen(fig, x, b, H, unten))
            x += b + gap
        _system(achsen[0], d, ymin, ymax, W[0], H)
        _nlinie(achsen[1], d, ymin, ymax)
        _mlinie(achsen[2], d, ymin, ymax)
        _querschnitt(achsen[3], d, W[3], H)
        x = links
        for b, t in zip(W, titel):
            fig.text((x + b / 2.0) / fw, (unten + H + 0.14) / (unten + H + oben), t, ha="center", va="bottom",
                     fontsize=9.5, fontweight="bold")
            x += b + gap
        return fig


def fig_system(E):
    return _fig_system(_daten_bew(E))


def fig_system_unbew(r):
    return _fig_system(_daten_unb(r))


def png_system(E):
    """Zeichnung der bewehrten Stütze als PNG (bytes) für das PDF. Bei einem Fehler leer (das PDF entsteht trotzdem)."""
    try:
        return _png(fig_system(E))
    except Exception:
        return ""


def png_system_unbew(r):
    try:
        return _png(fig_system_unbew(r))
    except Exception:
        return ""


def zeige_system(st, E):
    with st.expander("📐 System, Schnittgrößen und Querschnitt", expanded=True):
        _zeige(st, fig_system, E, breite=900)
        st.caption("Zeichnung zur Berechnung. Der Querschnitt ist maßstäblich, das System schematisch.")


def zeige_system_unbew(st, r):
    with st.expander("📐 System, Schnittgrößen und Querschnitt", expanded=True):
        _zeige(st, fig_system_unbew, r, breite=900)
        st.caption("Zeichnung zur Berechnung. Der Querschnitt ist maßstäblich, das System schematisch.")
