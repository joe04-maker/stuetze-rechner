"""Vergleich bewehrte ↔ unbewehrte Stütze: gleiche Stützen, N_Rd,max nebeneinander."""
import re

import altair as alt
import pandas as pd
import streamlit as st

import nennkruemmung_stuetze as nk
import unbewehrt_stuetze as ub

FARBE_UNB = "#6c8ebf"
FARBE_BEW = "#c0392b"


def _zahl(t):
    return float(t.replace(",", "."))


@st.cache_data(show_spinner=False)
def n_rd_bewehrt(b, h, l0, fck, e0, phi, c, bue, d_l, n_st, d1=0.0):
    """N_Rd,max [kN] der bewehrten Stütze, maßgebend ('Biegung'/'As,min')."""
    S = nk.Stuetze(b=b * 10, h=h * 10, l0=l0 * 1000, fck=float(fck), d1=d1 if d1 else c + bue + d_l / 2.0,
                   e0=e0 * 10, phi_ef=phi)
    As = n_st * 3.141592653589793 * d_l ** 2 / 4.0
    bieg, asmin = nk.n_rd_biegung(S, As), nk.n_rd_asmin(S, As)
    return min(bieg, asmin) / 1000.0, ("Biegung" if bieg <= asmin else "As,min")


def n_rd_unbewehrt(b, h, l0, fck, e0, phi=0.0):
    return ub.rechne_unbewehrt(b, h, l0, fck, e0, 1.0, phi_ef=phi)["N_Rd"]


def tabelle(faelle, l0, fck, phi, c, bue, d_l, n_st, d1=0.0):
    zeilen = []
    for b, h, e0 in faelle:
        nb, massg = n_rd_bewehrt(b, h, l0, fck, e0, phi, c, bue, d_l, n_st, d1)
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


def linie(b, h, l0, fck, phi, c, bue, d_l, n_st, e_max, schritte, d1=0.0):
    daten = []
    for k in range(schritte + 1):
        e0 = e_max * k / schritte
        daten.append(dict(e0=e0, Stütze="unbewehrt", N=n_rd_unbewehrt(b, h, l0, fck, e0, phi)))
        daten.append(dict(e0=e0, Stütze="bewehrt", N=n_rd_bewehrt(b, h, l0, fck, e0, phi, c, bue, d_l, n_st, d1)[0]))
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
        st.info(f"Abbildung für die Arbeit nicht verfügbar ({type(ex).__name__}: {ex}).")
        return
    try:
        png = pdf_export.balken_png(df)
        st.image(png, width=900)
        st.caption("Format für die Arbeit: 16 × 10 cm, Schrift 10 pt, Dezimalkomma.")
        k1, k2 = st.columns(2)
        k1.download_button("📄 Als PDF (für LaTeX)", pdf_export.balken_pdf(df), file_name="vergleich_balken.pdf",
                           mime="application/pdf", key="vg_abb_pdf", on_click="ignore")
        k2.download_button("🖼️ Als PNG (300 dpi)", png, file_name="vergleich_balken.png",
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
    t = pd.DataFrame({
        "Querschnitt": p["QS"],
        "unbewehrt zentrisch": p["uz"], "unbewehrt Ausmitte": p["ue"],
        "Abnahme unbewehrt [%]": (p["ue"] / p["uz"] - 1) * 100,
        "bewehrt zentrisch": p["bz"], "bewehrt Ausmitte": p["be"],
        "Abnahme bewehrt [%]": (p["be"] / p["bz"] - 1) * 100,
        "ΔN zentrisch [%]": (p["bz"] / p["uz"] - 1) * 100,
        "ΔN Ausmitte [%]": (p["be"] / p["ue"] - 1) * 100})
    f1, f1p = "{:.1f}", "{:+.1f}"
    return t.style.format({c: (f1p if "%" in c else f1) for c in t.columns if c != "Querschnitt"},
                          decimal=",", na_rep="–")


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
    st.markdown("#### Zahlen (N_Rd in kN)")
    st.dataframe(_zahlen(p), hide_index=True, width="stretch")
    st.caption("Abnahme: Verlust durch die Ausmitte gegenüber zentrisch. "
               "ΔN: Zuwachs der bewehrten gegenüber der unbewehrten Stütze.")
    saetze = _querschnitt_statt_bewehrung(p)
    if saetze:
        st.markdown("#### Querschnitt statt Bewehrung")
        for s_ in saetze:
            st.markdown("- " + s_)


def seite(l0, fck, phi, c, bue, d_l, n_st, d1=0.0):
    st.markdown(f"Gleiche Stützen, **unbewehrt** (EC2:2025-09, 14.4.5.2) gegen **bewehrt** ({n_st} Ø{d_l}, "
                f"Nennkrümmungsverfahren). Knicklänge l₀ = {l0:g} m, {ub.fck_klasse(fck)}, c_nom = {c:g} mm, "
                f"Bügel Ø{bue}, d₁ = {('%g mm' % d1) if d1 else 'automatisch'} und φ_eff,b = {phi:g} kommen aus der Seitenleiste. Bewehrung: immer wie dort "
                f"eingestellt (feste Stabwahl, auch im Automatik-Modus).")
    t1, t4, t2, t3 = st.tabs(["Tabelle", "Übersicht", "Abbildung für die Arbeit", "Verlauf über e0"])
    with t1:
        st.markdown("Eine Zeile je Fall: `b h e0` (cm, cm, cm). e0 = 0 bedeutet zentrisch.")
        text = st.text_area("Fälle", "20 20 0\n20 20 2\n25 25 0\n25 25 2,5\n30 30 0\n30 30 3",
                            height=150, key="vg_text")
        faelle, fehler = [], []
        for nr, z in enumerate(text.splitlines(), 1):
            z = z.strip()
            if not z or z.startswith("#"):
                continue
            try:
                t = [x for x in re.split(r"[;\s]+", z) if x]
                if len(t) not in (2, 3):
                    raise ValueError("erwartet: b h [e0]")
                faelle.append((_zahl(t[0]), _zahl(t[1]), _zahl(t[2]) if len(t) == 3 else 0.0))
            except Exception as ex:
                fehler.append(f"Zeile {nr}: „{z}“ → {ex}")
        for f in fehler:
            st.error(f)
        if st.button("Vergleich berechnen 📊", type="primary", key="vg_btn") or st.session_state.get("vg_df") is not None:
            if faelle:
                with st.spinner("Rechne …"):
                    df = tabelle(faelle, l0, fck, phi, c, bue, d_l, n_st, d1)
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
                st.session_state["vg_line"] = linie(b, h, l0, fck, phi, c, bue, d_l, n_st, e_max, schritte, d1)
        if st.session_state.get("vg_line") is not None:
            st.altair_chart(st.session_state["vg_line"], width="stretch")
            st.caption("Hinweis: Bei sehr großer Ausmitte geht die Tragfähigkeit der unbewehrten Stütze "
                       "gegen null (Φ ≥ 0). Als Bild speichern: Menü ⋮ → „Save as PNG“.")
