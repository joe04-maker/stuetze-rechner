"""Vergleich bewehrte ↔ unbewehrte Stütze: gleiche Stützen, N_Rd,max nebeneinander."""
import re

import altair as alt
import pandas as pd
import streamlit as st

import nennkruemmung_stuetze as nk
import unbewehrt_stuetze as ub

FARBE_UNB = "#6c8ebf"
FARBE_BEW = "#c0392b"



def tabelle_dauerhaft(name, start, **kw):
    """st.data_editor, dessen Inhalt beim Wechsel auf eine andere Seite erhalten bleibt."""
    key = f"tab_{name}"
    if key not in st.session_state:                     # neu oder nach dem Seitenwechsel aufgeräumt
        st.session_state[f"_basis_{name}"] = st.session_state.get(f"_stand_{name}", start)
    ed = st.data_editor(st.session_state[f"_basis_{name}"], key=key, **kw)
    st.session_state[f"_stand_{name}"] = ed
    return ed

def _zahl(t):
    return float(t.replace(",", "."))


@st.cache_data(show_spinner=False)
def n_rd_bewehrt(b, h, l0, fck, e0, phi, c, bue, d_l, n_st, d1=0.0, c_kr=8.0, system=2):
    """N_Rd,max [kN] der bewehrten Stütze, maßgebend ('Biegung'/'As,min')."""
    S = nk.Stuetze(b=b * 10, h=h * 10, l0=l0 * 1000, fck=float(fck), d1=d1 if d1 else c + bue + d_l / 2.0,
                   e0=e0 * 10, phi_ef=phi, c_r=c_kr, system=int(system))
    As = n_st * 3.141592653589793 * d_l ** 2 / 4.0
    bieg, asmin = nk.n_rd_biegung(S, As), nk.n_rd_asmin(S, As)
    return min(bieg, asmin) / 1000.0, ("Biegung" if bieg <= asmin else "As,min")


def n_rd_unbewehrt(b, h, l0, fck, e0, phi=0.0):
    return ub.rechne_unbewehrt(b, h, l0, fck, e0, 1.0, phi_ef=phi)["N_Rd"]


def tabelle(faelle, l0, fck, phi, c, bue, d_l, n_st, d1=0.0, c_kr=8.0, system=2):
    zeilen = []
    for b, h, e0 in faelle:
        nb, massg = n_rd_bewehrt(b, h, l0, fck, e0, phi, c, bue, d_l, n_st, d1, c_kr, system)
        nu = n_rd_unbewehrt(b, h, l0, fck, e0, phi)
        r = ub.rechne_unbewehrt(b, h, l0, fck, e0, 1.0, phi_ef=phi)
        zeilen.append(dict(
            Fall=f"{b:.0f}×{h:.0f}, " + ("zentrisch" if e0 == 0 else f"e0 = {e0:g} cm".replace(".", ",")),
            b=b, h=h, e0=e0,
            **{"λ": r["lam"], "N_Rd unbewehrt [kN]": nu, "N_Rd bewehrt [kN]": nb,
               "Zuwachs [kN]": nb - nu, "Zuwachs [%]": (nb / nu - 1) * 100 if nu > 0 else float("nan"),
               "Faktor bew./unbew.": nb / nu if nu > 0 else float("nan"), "maßgebend (bewehrt)": massg}))
    return pd.DataFrame(zeilen)


def balken(df):
    lang = df.melt(id_vars="Fall", value_vars=["N_Rd unbewehrt [kN]", "N_Rd bewehrt [kN]"],
                   var_name="Stütze", value_name="N_Rd")
    lang["Stütze"] = lang["Stütze"].str.replace("N_Rd ", "").str.replace(" [kN]", "")
    reihenfolge = list(df["Fall"])
    basis = alt.Chart(lang).encode(
        x=alt.X("Fall:N", sort=reihenfolge, title=None, axis=alt.Axis(labelAngle=-30)),
        xOffset=alt.XOffset("Stütze:N", sort=["unbewehrt", "bewehrt"]),
        y=alt.Y("N_Rd:Q", title="N_Rd,max [kN]"),
        color=alt.Color("Stütze:N", sort=["unbewehrt", "bewehrt"],
                        scale=alt.Scale(domain=["unbewehrt", "bewehrt"], range=[FARBE_UNB, FARBE_BEW]),
                        legend=alt.Legend(title=None, orient="top")),
        tooltip=["Fall", "Stütze", alt.Tooltip("N_Rd:Q", title="N_Rd [kN]", format=".1f")])
    text = basis.mark_text(dy=-6, fontSize=11).encode(text=alt.Text("N_Rd:Q", format=".0f"))
    return (basis.mark_bar() + text).properties(height=380)


def linie(b, h, l0, fck, phi, c, bue, d_l, n_st, e_max, schritte, d1=0.0, c_kr=8.0, system=2):
    daten = []
    for k in range(schritte + 1):
        e0 = e_max * k / schritte
        daten.append(dict(e0=e0, Stütze="unbewehrt", N=n_rd_unbewehrt(b, h, l0, fck, e0, phi)))
        daten.append(dict(e0=e0, Stütze="bewehrt", N=n_rd_bewehrt(b, h, l0, fck, e0, phi, c, bue, d_l, n_st, d1, c_kr,
                                                                  system)[0]))
    df = pd.DataFrame(daten)
    return alt.Chart(df).mark_line(point=True).encode(
        x=alt.X("e0:Q", title="Lastausmitte e0 [cm]"),
        y=alt.Y("N:Q", title="N_Rd,max [kN]", scale=alt.Scale(zero=True)),
        color=alt.Color("Stütze:N", scale=alt.Scale(domain=["unbewehrt", "bewehrt"],
                                                    range=[FARBE_UNB, FARBE_BEW]),
                        legend=alt.Legend(title=None, orient="top")),
        tooltip=["Stütze", alt.Tooltip("e0:Q", format=".2f"), alt.Tooltip("N:Q", format=".1f")]
    ).properties(height=380)


def _pdf_knopf(df, l0, fck, phi, c, bue, d_l, n_st, d1):
    """PDF mit Tabelle und Balkendiagramm (braucht pdf_export/reportlab; fehlt es, bleibt der Knopf weg)."""
    try:
        import pdf_export
    except Exception as ex:
        st.info(f"PDF-Ausgabe nicht verfügbar ({type(ex).__name__}: {ex}). In requirements.txt muss reportlab stehen.")
        return
    try:
        notiz = (f"Gleiche Stützen, unbewehrt (EC2:2025-09, 14.4.5.2) gegen bewehrt ({n_st} Ø{d_l}, "
                 f"Nennkrümmungsverfahren). Knicklänge l<sub>0</sub> = {nk.fmt(l0, 2)} m · Beton {ub.fck_klasse(fck)} · "
                 f"c<sub>nom</sub> = {nk.fmt(c, 0)} mm · Bügel Ø{bue} · "
                 f"d<sub>1</sub> = {(nk.fmt(d1, 0) + ' mm') if d1 else 'automatisch'} · φ<sub>eff,b</sub> = {nk.fmt(phi, 2)}")
        pdf = pdf_export.pdf_bericht("Vergleich bewehrte ↔ unbewehrte Stütze",
                                     "Maximale Tragfähigkeit nebeneinander",
                                     [pdf_export.vergleich_html(df), pdf_export.balken_png(df)], [notiz],
                                     querformat=True)
        st.download_button("📄 Als PDF speichern", pdf, file_name="vergleich_bewehrt_unbewehrt.pdf",
                           mime="application/pdf", key="vg_pdf", on_click="ignore")
    except Exception as ex:
        st.warning(f"PDF nicht möglich: {type(ex).__name__}: {ex}")


def _abbildung_arbeit(df):
    """Balkendiagramm im Format für die Bachelorarbeit (16 × 10 cm, deutsches Zahlenformat) zum Herunterladen."""
    try:
        import pdf_export
    except Exception as ex:
        st.info(f"Balkendiagramm nicht verfügbar ({type(ex).__name__}: {ex}).")
        return
    try:
        png = pdf_export.balken_png(df)
        st.image(png, width=900)
        st.caption("Format: 16 × 10 cm, Schrift 10 pt, Dezimalkomma.")
        k1, k2 = st.columns(2)
        k1.download_button("📄 Als PDF speichern", pdf_export.balken_pdf(df), file_name="vergleich_balken.pdf",
                           mime="application/pdf", key="vg_abb_pdf", on_click="ignore")
        k2.download_button("🖼️ Als PNG speichern (300 dpi)", png, file_name="vergleich_balken.png",
                           mime="image/png", key="vg_abb_png", on_click="ignore")
    except Exception as ex:
        st.warning(f"Abbildung nicht möglich: {type(ex).__name__}: {ex}")


def _k(x, n=1):
    """Zahl mit Dezimalkomma."""
    return f"{x:.{n}f}".replace(".", ",")


def _qs(b, h):
    return f"{b:.0f}×{h:.0f}"


def _paare(df):
    """Je Querschnitt: N_Rd zentrisch und mit Ausmitte, unbewehrt und bewehrt."""
    zeilen = []
    for (b, h), g in df.groupby(["b", "h"], sort=False):
        z, e = g[g["e0"] == 0], g[g["e0"] > 0]
        zeilen.append(dict(
            QS=_qs(b, h), A=b * h, e0=(e["e0"].iloc[0] if len(e) else None),
            uz=(z["N_Rd unbewehrt [kN]"].iloc[0] if len(z) else None),
            ue=(e["N_Rd unbewehrt [kN]"].iloc[0] if len(e) else None),
            bz=(z["N_Rd bewehrt [kN]"].iloc[0] if len(z) else None),
            be=(e["N_Rd bewehrt [kN]"].iloc[0] if len(e) else None)))
    # Prozente aus den angezeigten, auf 0,1 kN gerundeten Werten (wie in der Arbeit)
    return pd.DataFrame(zeilen).round({"uz": 1, "ue": 1, "bz": 1, "be": 1})


def _balken_lastfall(p, exz):
    """Balken unbewehrt/bewehrt je Querschnitt mit Zuwachs Δ_N in %."""
    su, sb = ("ue", "be") if exz else ("uz", "bz")
    p = p.dropna(subset=[su, sb])
    if p.empty:
        return None
    lang = pd.DataFrame(
        [dict(QS=r.QS, Stütze="unbewehrt", N=r[su]) for _, r in p.iterrows()]
        + [dict(QS=r.QS, Stütze="bewehrt", N=r[sb]) for _, r in p.iterrows()])
    lang["Text"] = lang["N"].map(lambda x: _k(x))
    zuw = p.assign(D=(p[sb] / p[su] - 1) * 100, Y=p[[su, sb]].max(axis=1))
    zuw["Text"] = zuw["D"].map(lambda x: "ΔN = +" + _k(x) + " %")
    reihe = list(p["QS"])
    farbe = alt.Color("Stütze:N", sort=["unbewehrt", "bewehrt"],
                      scale=alt.Scale(domain=["unbewehrt", "bewehrt"], range=[FARBE_UNB, FARBE_BEW]),
                      legend=alt.Legend(title=None, orient="top"))
    x = alt.X("QS:N", sort=reihe, title="Querschnitt in cm", axis=alt.Axis(labelAngle=0))
    ymax = float(zuw["Y"].max()) * 1.18
    basis = alt.Chart(lang).encode(
        x=x, xOffset=alt.XOffset("Stütze:N", sort=["unbewehrt", "bewehrt"]),
        y=alt.Y("N:Q", title="N_Rd in kN", scale=alt.Scale(domain=[0, ymax]), axis=alt.Axis(format="d")), color=farbe,
        tooltip=["QS", "Stütze", alt.Tooltip("N:Q", title="N_Rd [kN]", format=".1f")])
    werte = basis.mark_text(dy=-7, fontSize=12).encode(text="Text:N")
    pille = alt.Chart(zuw).mark_text(dy=-26, fontSize=13, fontWeight="bold").encode(
        x=x, y="Y:Q", text="Text:N")
    return (basis.mark_bar() + werte + pille).properties(height=360)


def _balken_ausmitte(p):
    """Einfluss der Ausmitte: gestrichelt zentrisch, gefüllt mit Ausmitte, Abminderung in %."""
    p = p.dropna(subset=["uz", "ue", "bz", "be"])
    if p.empty:
        return None
    lang = []
    for _, r in p.iterrows():
        for st_, z, e in (("unbewehrt", r.uz, r.ue), ("bewehrt", r.bz, r.be)):
            lang.append(dict(QS=r.QS, Stütze=st_, Nz=z, Ne=e, Text=_k((e / z - 1) * 100) + " %"))
    lang = pd.DataFrame(lang)
    reihe = list(p["QS"])
    farbe = alt.Color("Stütze:N", sort=["unbewehrt", "bewehrt"],
                      scale=alt.Scale(domain=["unbewehrt", "bewehrt"], range=[FARBE_UNB, FARBE_BEW]),
                      legend=alt.Legend(title=None, orient="top"))
    enc = dict(x=alt.X("QS:N", sort=reihe, title="Querschnitt in cm", axis=alt.Axis(labelAngle=0)),
               xOffset=alt.XOffset("Stütze:N", sort=["unbewehrt", "bewehrt"]))
    ymax = float(lang["Nz"].max()) * 1.12
    zentr = alt.Chart(lang).mark_bar(fillOpacity=0, strokeDash=[5, 3], strokeWidth=1.6).encode(
        y=alt.Y("Nz:Q", title="N_Rd in kN", scale=alt.Scale(domain=[0, ymax]), axis=alt.Axis(format="d")),
        stroke=alt.Stroke("Stütze:N", sort=["unbewehrt", "bewehrt"],
                          scale=alt.Scale(domain=["unbewehrt", "bewehrt"], range=[FARBE_UNB, FARBE_BEW]),
                          legend=None),
        tooltip=["QS", "Stütze", alt.Tooltip("Nz:Q", title="zentrisch [kN]", format=".1f")], **enc)
    exz = alt.Chart(lang).mark_bar(opacity=0.9).encode(
        y="Ne:Q", color=farbe,
        tooltip=["QS", "Stütze", alt.Tooltip("Ne:Q", title="mit Ausmitte [kN]", format=".1f")], **enc)
    txt = alt.Chart(lang).mark_text(dy=-8, fontSize=12, fontWeight="bold").encode(
        y="Nz:Q", text="Text:N", **enc)
    return (zentr + exz + txt).properties(height=360)


def _zahlen(p):
    """Tabelle wie in der Arbeit: Spalten je Querschnitt zentrisch/exzentrisch, Zeilen N_Rd und ΔN."""
    def z(v, plus=False):
        if pd.isna(v):
            return "–"
        return (f"{v:+.1f}" if plus else f"{v:.1f}").replace(".", ",")

    def punkt(f):
        return f'<span style="display:inline-block;width:.7em;height:.7em;background:{f};margin-right:.4em"></span>'

    rand = "1px solid rgba(128,128,128,.35)"
    th = f'style="padding:4px 10px;text-align:center;border-bottom:{rand}"'
    td = 'style="padding:4px 10px;text-align:right"'
    k1 = "".join(f'<th colspan="2" {th}>{r.QS}</th>' for _, r in p.iterrows())
    k2 = "".join(f'<th {th}>zentrisch</th><th {th}>exz.</th>' for _ in range(len(p)))
    zeilen = [
        (punkt(FARBE_BEW) + "N<sub>Rd</sub> bewehrt [kN]", [(r.bz, r.be) for _, r in p.iterrows()], False),
        (punkt(FARBE_UNB) + "N<sub>Rd</sub> unbewehrt [kN]", [(r.uz, r.ue) for _, r in p.iterrows()], False),
        ("Δ<sub>N</sub> [%]", [((r.bz / r.uz - 1) * 100, (r.be / r.ue - 1) * 100) for _, r in p.iterrows()], True),
    ]
    body = ""
    for i, (name, werte, plus) in enumerate(zeilen):
        oben = f";border-top:{rand}" if i == 2 else ""
        zellen = "".join(f'<td {td[:-1]}{oben}">{z(a_, plus)}</td><td {td[:-1]}{oben}">{z(b_, plus)}</td>'
                         for a_, b_ in werte)
        body += f'<tr><td style="padding:4px 10px;white-space:nowrap{oben}">{name}</td>{zellen}</tr>'
    return (f'<table style="border-collapse:collapse;font-size:0.95rem;margin-bottom:.5rem">'
            f'<thead><tr><th style="border-bottom:{rand}"></th>{k1}</tr>'
            f'<tr><th style="border-bottom:{rand}"></th>{k2}</tr></thead><tbody>{body}</tbody></table>')


def _querschnitt_statt_bewehrung(p):
    """Trägt ein größerer unbewehrter Querschnitt mehr als ein kleinerer bewehrter?"""
    saetze = []
    for su, sb, name in (("uz", "bz", "zentrisch"), ("ue", "be", "mit Ausmitte")):
        q = p.dropna(subset=[su, sb]).sort_values("A")
        for _, rb in q.iterrows():
            for _, ru in q[q["A"] > rb.A].iterrows():
                if ru[su] >= rb[sb]:
                    saetze.append(f"**{name}:** unbewehrt {ru.QS} trägt {_k(ru[su])} kN, bewehrt {rb.QS} "
                                  f"nur {_k(rb[sb])} kN (+{_k((ru[su] / rb[sb] - 1) * 100)} %).")
                    break
    return saetze


def uebersicht(df):
    """Vergleichsseite: Lastfall umschalten, Balken mit Δ_N, Einfluss der Ausmitte, Zahlen."""
    p = _paare(df)
    wahl = st.segmented_control("Lastfall", ["zentrisch", "mit Ausmitte"], default="zentrisch",
                                key="vg_lastfall")
    ch = _balken_lastfall(p, wahl == "mit Ausmitte")
    st.markdown("#### Zuwachs durch die Bewehrung")
    if ch is None:
        st.info("Für diesen Lastfall gibt es keine Fälle in der Tabelle.")
    else:
        st.altair_chart(ch, width="stretch")
    ch2 = _balken_ausmitte(p)
    if ch2 is not None:
        st.markdown("#### Einfluss der Ausmitte")
        st.caption("Gestrichelt: zentrisch, gefüllt: mit Ausmitte. Die Zahl zeigt die Abnahme gegenüber zentrisch.")
        st.altair_chart(ch2, width="stretch")
    st.markdown("#### Zahlen")
    st.markdown(_zahlen(p), unsafe_allow_html=True)
    st.caption("$\\Delta_N$: Zuwachs der bewehrten gegenüber der unbewehrten Stütze.")
    saetze = _querschnitt_statt_bewehrung(p)
    if saetze:
        st.markdown("#### Querschnitt statt Bewehrung")
        for s_ in saetze:
            st.markdown("- " + s_)


def seite(l0, fck, phi, c, bue, d_l, n_st, d1=0.0, c_kr=8.0, system=2):
    st.markdown(f"Gleiche Stützen, **unbewehrt** (EC2:2025-09, 14.4.5.2) gegen **bewehrt** ({n_st} Ø{d_l}, "
                f"Nennkrümmungsverfahren). Eulerfall {system}, Knicklänge l₀ = {l0:g} m, {ub.fck_klasse(fck)}, c_nom = {c:g} mm, "
                f"Bügel Ø{bue}, d₁ = {('%g mm' % d1) if d1 else 'automatisch'}, φ_eff,b = {phi:g} und c = {c_kr:g} kommen aus der Seitenleiste "
                f"und dem Feld „Bewehrung und Betondeckung“ im Tab „Bewehrte Stütze“. Bewehrung: immer die Vorgabe "
                f"{n_st} Ø{d_l}, auch wenn dort „Bemessung“ gewählt ist.")
    t1, t4, t2, t3 = st.tabs(["Tabelle", "Übersicht", "Balkendiagramm", "Verlauf über Ausmitte"])
    with t1:
        st.caption("Eine Zeile je Fall. e0 = 0: zentrisch. "
                   "Zeile hinzufügen: in die leere letzte Zeile klicken; löschen: Zeile links markieren, dann 🗑.")
        sb, sh, se = "Breite b (cm)", "Höhe h (cm)", "Ausmitte e0 (cm)"
        start = pd.DataFrame([{sb: b_, sh: h_, se: e_} for b_, h_, e_ in
                              ((20, 20, 0), (20, 20, 2), (25, 25, 0), (25, 25, 2.5), (30, 30, 0), (30, 30, 3))])
        zahl = dict(min_value=10.0, max_value=200.0, step=0.5, format="localized", required=True)
        ed = tabelle_dauerhaft("vg", start, num_rows="dynamic", hide_index=True, width="stretch", column_config={
            sb: st.column_config.NumberColumn(**zahl), sh: st.column_config.NumberColumn(**zahl),
            se: st.column_config.NumberColumn(min_value=0.0, max_value=100.0, step=0.1, default=0.0,
                                              format="localized", help="Lastausmitte am Stützenkopf; 0 = zentrisch")})
        faelle = [(float(r[sb]), float(r[sh]), 0.0 if pd.isna(r[se]) else float(r[se]))
                  for _, r in ed.iterrows() if not (pd.isna(r[sb]) or pd.isna(r[sh]))]
        if st.button("Vergleich berechnen 📊", type="primary", key="vg_btn") or st.session_state.get("vg_df") is not None:
            if faelle:
                with st.spinner("Rechne …"):
                    df = tabelle(faelle, l0, fck, phi, c, bue, d_l, n_st, d1, c_kr, system)
                st.session_state["vg_df"] = df
        df = st.session_state.get("vg_df")
        if df is not None:
            st.dataframe(
                df.drop(columns=["b", "h", "e0"]).style.format({"λ": "{:.1f}", "N_Rd unbewehrt [kN]": "{:.1f}", "N_Rd bewehrt [kN]": "{:.1f}",
                                 "Zuwachs [kN]": "{:+.1f}", "Zuwachs [%]": "{:+.0f} %",
                                 "Faktor bew./unbew.": "{:.2f}"}, decimal=",") ,
                hide_index=True, width="stretch")
            st.download_button("Tabelle als CSV ⬇️", df.drop(columns=["b", "h", "e0"]).to_csv(index=False, sep=";", decimal=","),
                               "vergleich_bewehrt_unbewehrt.csv", "text/csv")
            _pdf_knopf(df, l0, fck, phi, c, bue, d_l, n_st, d1)
    with t4:
        df = st.session_state.get("vg_df")
        if df is None:
            st.info("Zuerst im Tab **Tabelle** auf „Vergleich berechnen“ klicken.")
        else:
            uebersicht(df)
    with t2:
        df = st.session_state.get("vg_df")
        if df is None:
            st.info("Zuerst im Tab **Tabelle** auf „Vergleich berechnen“ klicken.")
        else:
            _abbildung_arbeit(df)
    with t3:
        a1, a2, a3, a4 = st.columns(4)
        b = a1.number_input("Breite b (cm)", 10.0, 200.0, 30.0, 5.0, key="vg_b")
        h = a2.number_input("Höhe h (cm)", 10.0, 200.0, 30.0, 5.0, key="vg_h")
        e_max = a3.number_input("e0 bis (cm)", 0.5, 100.0, round(h / 3, 1), 0.5, key="vg_emax")
        schritte = a4.selectbox("Punkte", [6, 8, 10, 12], index=2, key="vg_n")
        if st.button("Verlauf zeichnen 📈", key="vg_line_btn"):
            with st.spinner("Rechne …"):
                st.session_state["vg_line"] = linie(b, h, l0, fck, phi, c, bue, d_l, n_st, e_max, schritte, d1, c_kr,
                                                    system)
        if st.session_state.get("vg_line") is not None:
            st.altair_chart(st.session_state["vg_line"], width="stretch")
            st.caption("Hinweis: Bei sehr großer Ausmitte geht die Tragfähigkeit der unbewehrten Stütze "
                       "gegen null (Φ ≥ 0). Als Bild speichern: Menü ⋮ → „Save as PNG“.")
