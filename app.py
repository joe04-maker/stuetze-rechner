"""Streamlit-Oberfläche: bewehrte (Nennkrümmungsverfahren) und unbewehrte Stütze (Abschnitt 14), DIN EN 1992-1-1."""
import math
import re

import pandas as pd
import streamlit as st

import nennkruemmung_stuetze as nk
import unbewehrt_stuetze as ub
import vergleich
try:
    import abbildungen as abb          # N–M-Diagramm (braucht matplotlib); fehlt es, läuft das Programm trotzdem
except Exception as _ex:
    abb = None
    _ABB_FEHLER = f"{type(_ex).__name__}: {_ex}"
try:
    import pdf_export                  # PDF-Ausdruck (braucht reportlab); fehlt es, läuft das Programm trotzdem
except Exception as _ex:
    pdf_export = None
    _PDF_FEHLER = f"{type(_ex).__name__}: {_ex}"

st.set_page_config(page_title="Tragfähigkeit von Betonstützen", page_icon="🏗️", layout="wide")
st.title("🏗️ Tragfähigkeit von Betonstützen")
st.caption("Bewehrte und unbewehrte Stütze nach DIN EN 1992-1-1:2025-09")


def html(text):
    st.markdown(text, unsafe_allow_html=True)


def _esc(text):
    """Text für HTML maskieren (Eingabezeilen im PDF-Kopf)."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def eigenlast(b_cm, h_cm, l_m, kreis=False):
    """Stützeneigengewicht G_k = A_c·l·25 kN/m³ [kN]; A_c = b·h oder π·D²/4 (Kreis, D = h)."""
    a_c = math.pi * (h_cm / 100.0) ** 2 / 4.0 if kreis else b_cm / 100.0 * h_cm / 100.0
    return a_c * l_m * GAMMA_BETON if mit_g else 0.0


def ned(nk_kn, b_cm, h_cm, l_m, kreis=False):
    """Bemessungswert: N_Ed = 1,5·N_k (+ 1,35·G_k, wenn Eigenlast gewählt)."""
    return GAMMA_Q * nk_kn + GAMMA_G * eigenlast(b_cm, h_cm, l_m, kreis)


def zeilen_ned(text, l_m):
    """Variantenzeilen 'b h N_k …' -> 'b h N_Ed …' (3. Wert mit Teilsicherheitsbeiwerten)."""
    out = []
    for z in text.splitlines():
        t = z.replace(";", " ").split()
        if len(t) >= 3 and not z.strip().startswith("#"):
            try:
                t[2] = f"{ned(float(t[2].replace(',', '.')), float(t[0].replace(',', '.')), float(t[1].replace(',', '.')), l_m):.2f}".replace(".", ",")
                z = " ".join(t)
            except ValueError:
                pass
        out.append(z)
    return "\n".join(out)


GAMMA_Q, GAMMA_G, GAMMA_BETON = 1.5, 1.35, 25.0

UNTERTITEL = "Nennkrümmungsverfahren nach DIN EN 1992-1-1"


def pdf_knopf(erzeuge, dateiname, key, label="📄 Als PDF speichern"):
    """Download-Knopf „Als PDF speichern“. erzeuge() liefert das PDF (bytes). Ein Fehler stört die Berechnung nicht."""
    if pdf_export is None:
        st.info(f"PDF-Ausgabe nicht verfügbar ({_PDF_FEHLER}). In requirements.txt muss reportlab stehen.")
        return
    try:
        st.download_button(label, erzeuge(), file_name=dateiname, mime="application/pdf",
                           key=key, on_click="ignore")          # „ignore“: kein Neuladen, das Ergebnis bleibt stehen
    except Exception as ex:
        st.warning(f"PDF nicht möglich: {type(ex).__name__}: {ex}")


def last_text(nk_kn, b_cm, h_cm, kreis=False):
    """Zeile zur Last für das PDF (HTML)."""
    s = (f"Last: N<sub>k</sub> = {nk.fmt(nk_kn, 2)} kN → N<sub>Ed</sub> = 1,5 · N<sub>k</sub>")
    if mit_g:
        s += f" + 1,35 · G<sub>k</sub> (G<sub>k</sub> = {nk.fmt(eigenlast(b_cm, h_cm, l_sys, kreis), 2)} kN)"
    return s + f" = {nk.fmt(ned(nk_kn, b_cm, h_cm, l_sys, kreis), 2)} kN"


def pdf_notizen(bewehrt, extra=(), n_st=None):
    """Randbedingungen aus der Seitenleiste für den Kopf des PDF (HTML-Zeilen). n_st: Stabanzahl, falls abweichend."""
    if system == 2:
        geo = f"Knicklänge l<sub>0</sub> = {nk.fmt(l0, 2)} m"
    else:
        geo = (f"Eulerfall {system} ({nk.EULER[system]['lager']}), l = {nk.fmt(l_sys, 2)} m, "
               f"l<sub>0</sub> = {nk.fmt(l0, 2)} m")
    z = [f"{geo} · Beton {ub.fck_klasse(fck)} · Kriechzahl φ<sub>eff,b</sub> = {nk.fmt(phi, 2)}"]
    if bewehrt:
        bew = f"{int(n_st or n)} Ø{int(dl)} vorgegeben" if modus == "fix" else "vom Programm bemessen"
        z.append(f"Bewehrung: {bew} · Bügel Ø{int(bue)} · Nennbetondeckung c<sub>nom</sub> = {nk.fmt(c, 0)} mm")
    return z + list(extra)


def basis(l0, fck, phi, c, bue, modus, dl, n, d1, deck=None):
    return dict(l0_m=l0, fck=fck, e0_cm=0.0, phi_ef=phi, c_nom_mm=c, d_bue_mm=float(bue),
                modus=modus, d_l=int(dl), n_st=int(n), d1_mm=d1 or None, deck=deck, c_r=float(c_kr), system=system)


def _varianten_zeilen(text):
    """Variantenzeilen 'b h N_k [fck [e0]]' -> Liste (Zeile, [Werte]) oder (Zeile, Fehlertext)."""
    out = []
    for z in zeilen_ned(text, l_sys).splitlines():
        z = z.strip()
        if not z or z.startswith("#"):
            continue
        t = [x for x in re.split(r"[;\s]+", z) if x]
        out.append((z, t) if len(t) in (3, 4, 5) else (z, "erwartet: b h N_k [fck [e0]]"))
    return out


_SEITE = "wie Seitenleiste"
SP_B, SP_H, SP_N, SP_C, SP_E = "Breite b (cm)", "Höhe h (cm)", "N_k (kN)", "Beton", "Ausmitte e0 (cm)"


def _start(zeilen):
    """Startwerte der Eingabetabelle: (b, h, N_k, e0) je Variante."""
    return pd.DataFrame([{SP_B: b, SP_H: h, SP_N: N, SP_C: _SEITE, SP_E: e0} for b, h, N, e0 in zeilen])


def varianten_eingabe(start, key):
    """Eingabetabelle der Varianten -> Text 'b h N_k fck e0' je Zeile für die Rechenfunktionen."""
    st.caption(f"Eine Zeile je Variante. N_k charakteristisch, N_Ed = 1,5 · N_k{' + 1,35 · G_k' if mit_g else ''}. "
               f"Beton „{_SEITE}“ = {ub.fck_klasse(fck)}. e0 = 0: zentrisch. "
               "Zeile hinzufügen: in die leere letzte Zeile klicken; löschen: Zeile links markieren, dann 🗑.")
    zahl = dict(format="localized", required=True)
    ed = vergleich.tabelle_dauerhaft(key, start, num_rows="dynamic", hide_index=True, width="stretch", column_config={
        SP_B: st.column_config.NumberColumn(min_value=10.0, max_value=200.0, step=0.5, **zahl),
        SP_H: st.column_config.NumberColumn(min_value=10.0, max_value=200.0, step=0.5, **zahl),
        SP_N: st.column_config.NumberColumn(min_value=0.1, max_value=100000.0, step=0.1, **zahl,
                                            help="Charakteristische Normalkraft (Druck positiv)"),
        SP_C: st.column_config.SelectboxColumn(options=[_SEITE] + [ub.fck_klasse(f) for f in nk.FCK_OPTIONEN],
                                               default=_SEITE, required=True),
        SP_E: st.column_config.NumberColumn(min_value=0.0, max_value=100.0, step=0.1, default=0.0, format="localized",
                                            help="Lastausmitte am Stützenkopf; 0 = zentrisch"),
    })
    zeilen = []
    for _, r in ed.iterrows():
        if any(pd.isna(r[k]) for k in (SP_B, SP_H, SP_N)):
            continue
        f = fck if (pd.isna(r[SP_C]) or r[SP_C] == _SEITE) else int(str(r[SP_C])[1:].split("/")[0])
        e0 = 0.0 if pd.isna(r[SP_E]) else float(r[SP_E])
        zeilen.append(f"{float(r[SP_B]):g} {float(r[SP_H]):g} {float(r[SP_N]):g} {f:g} {e0:g}")
    return "\n".join(zeilen)


def teile_alle_bewehrt(text):
    """Alle Varianten mit Zeichnung, Rechenweg und N–M-Diagramm für ein PDF; zwischen den Varianten Seitenumbruch."""
    teile, nr = [], 0
    for z, t in _varianten_zeilen(text):
        nr += 1
        if teile:
            teile.append("<pagebreak>")
        try:
            if isinstance(t, str):
                raise ValueError(t)
            kw = basis(l0, fck, phi, c, bue, modus, dl, n, d1, deck)
            kw["e0_cm"] = nk._zahl(t[4]) if len(t) == 5 else 0.0
            if len(t) >= 4:
                kw["fck"] = nk._zahl(t[3])
            E = nk.berechne(nk._zahl(t[0]), nk._zahl(t[1]), N_Ed_kN=nk._zahl(t[2]), **kw)
            teile.append(f"<h3>Variante {nr}: {nk.fmt(E.S.b / 10, 0)} × {nk.fmt(E.S.h / 10, 0)} cm, "
                         f"e<sub>0</sub> = {nk.fmt(E.S.e0 / 10, 1)} cm</h3>")
            if abb is not None:
                teile.append(abb.png_system(E))
            teile.append(nk.ausgabe(E))
            if abb is not None:
                teile.append(abb.png_nm(E))
        except Exception as ex:
            teile.append(f"<h3>Variante {nr}</h3><p>Zeile „{_esc(z)}“: Eingabefehler: {_esc(str(ex))}</p>")
    return teile


def teile_alle_unbewehrt(text):
    """Alle unbewehrten Varianten mit Zeichnung und Rechenweg für ein PDF."""
    teile, nr = [], 0
    for z, t in _varianten_zeilen(text):
        nr += 1
        if teile:
            teile.append("<pagebreak>")
        try:
            if isinstance(t, str):
                raise ValueError(t)
            r = ub.rechne_unbewehrt(ub._zahl(t[0]), ub._zahl(t[1]), l0, ub._zahl(t[3]) if len(t) >= 4 else fck,
                                    ub._zahl(t[4]) if len(t) == 5 else 0.0, ub._zahl(t[2]), phi_ef=phi)
            r["system"] = system
            teile.append(f"<h3>Variante {nr}: {nk.fmt(r['b'], 0)} × {nk.fmt(r['h'], 0)} cm, "
                         f"e<sub>0</sub> = {nk.fmt(r['e0'], 1)} cm</h3>")
            if abb is not None:
                teile.append(abb.png_system_unbew(r))
            teile.append(ub.ausgabe_unbewehrt(r))
        except Exception as ex:
            teile.append(f"<h3>Variante {nr}</h3><p>Zeile „{_esc(z)}“: Eingabefehler: {_esc(str(ex))}</p>")
    return teile


# ---------------------------------------------------------------------------
# Eingaben, die beim Seitenwechsel erhalten bleiben (Werte in st.session_state)
# ---------------------------------------------------------------------------
_BEW_BEM = "Bemessung: erforderliche Bewehrung ermitteln"
_BEW_NW = "Nachweis: Bewehrung vorgeben"
_EXPO = [nk.MANUELL] + list(nk.EXPO_KLASSEN)
STANDARD = {
    # gemeinsam (Seitenleiste)
    "e_mit_g": False, "e_system": 2, "e_l0": 2.90, "e_fck": 25, "e_phi": 2.0, "e_c_kr": 8,
    # Bewehrung und Betondeckung
    "e_modus": _BEW_NW, "e_bue": 8, "e_dl": nk.STAB_D[0], "e_n": nk.STAB_N[0], "e_d1": 0.0,
    "e_expo": _EXPO[2], "e_verfahren": nk.VERFAHREN[0], "e_erc": nk.ERC_KLASSEN[4], "e_skl": nk.S_KLASSEN[3],
    "e_nd": nk.NUTZUNGSDAUER[0], "e_dcdev": list(nk.DC_DEV_FAELLE)[0], "e_c_hand": 20.0,
    # Einzelberechnungen
    "bew_b": 20.0, "bew_h": 20.0, "bew_N": 381.5, "bew_e0": 0.0, "bew_form": "Rechteck", "bew_D": 30.0,
    "ub_b": 30.0, "ub_h": 30.0, "ub_e0": 0.0, "ub_N": 200.0,
}
for _k, _v in STANDARD.items():          # setzt Startwerte und verhindert das Löschen beim Seitenwechsel
    st.session_state[_k] = st.session_state.get(_k, _v)

modus = bue = dl = n = c = d1 = deck = None   # werden von bewehrung_eingaben() gesetzt


def _system_gewechselt():
    """Beim Wechsel des Systems c vorbelegen: Kragstütze (nicht ausgesteift) c = 10, sonst c = 8."""
    st.session_state["e_c_kr"] = 10 if st.session_state.get("e_system") == 1 else 8

with st.sidebar:
    st.header("Gemeinsame Eingaben")
    st.caption("Gelten für alle Tabs.")
    system = st.selectbox(
        "Statisches System", [1, 2, 3, 4], key="e_system", on_change=_system_gewechselt,
        format_func=lambda v: f"Eulerfall {v}: {nk.EULER[v]['lager']} (β = {str(nk.EULER[v]['beta']).replace('.', ',')})",
        help="Die Last greift mit der Ausmitte e₀ am Stützenkopf an. Eulerfall 1: Moment über die Höhe konstant, "
             "maßgebend an der Einspannung. Eulerfall 3 und 4: am eingespannten Fuß −0,5·N·e₀ "
             "(Übertragungsfaktor 0,5), M_Ed nach Gl. (O.13).")
    l_sys = st.number_input("Stützenlänge l (m)", min_value=0.1, max_value=20.0, step=0.05, format="%.2f", key="e_l0")
    l0 = nk.EULER[system]["beta"] * l_sys
    st.caption(f"Knicklänge l₀ = β·l = {str(nk.EULER[system]['beta']).replace('.', ',')} · "
               f"{l_sys:.2f} = {l0:.2f} m".replace(".", ",").replace("β·l", "β·l"))
    fck = st.selectbox("f_ck (N/mm²)", nk.FCK_OPTIONEN, key="e_fck")
    phi = st.number_input("Kriechzahl φ_eff,b (-)", min_value=0.0, max_value=5.0, step=0.1, key="e_phi")
    c_kr = st.selectbox("Krümmungsbeiwert c (bewehrte Stütze)", [8, 10], key="e_c_kr",
                        format_func=lambda v: "8 – ausgesteift, O.7.2(4)" if v == 8 else "10 – nicht ausgesteift",
                        help="e₂ = (1/r)·l₀²/c. Nach DIN EN 1992-1-1:2025-09, O.7.2(4) gilt für ausgesteifte "
                             "Stützen c = 8, für nicht ausgesteifte (Kragstütze) darf c = 10 angesetzt werden.")
    mit_g = st.checkbox("Eigenlast der Stütze berücksichtigen (G_k = A_c·l·25 kN/m³)", key="e_mit_g")
    st.caption("Eingegeben wird die charakteristische Normalkraft N_k; N_Ed = 1,5·N_k (+ 1,35·G_k).")


def bewehrung_eingaben():
    """Aufklappbares Feld „Bewehrung und Betondeckung“; setzt die globalen Werte modus, bue, dl, n, c, d1, deck."""
    global modus, bue, dl, n, c, d1, deck
    ss = st.session_state
    if ss.get("e_modus") not in (_BEW_BEM, _BEW_NW):
        ss["e_modus"] = _BEW_NW
    modus = "auto" if ss["e_modus"] == _BEW_BEM else "fix"
    with st.expander("Bewehrung und Betondeckung", expanded=False):
        k_bew, k_deck = st.columns(2, gap="large")
        with k_bew:
            st.markdown("**Bewehrung**")
            st.radio("Bewehrung", [_BEW_BEM, _BEW_NW], key="e_modus", label_visibility="collapsed",
                     help="Bemessung: Das Programm ermittelt A_s,erf und wählt die kleinste ausreichende "
                          "Bewehrung (erst 4 Stäbe mit steigendem Ø, dann 6, 8, … Stäbe). "
                          "Nachweis: Die Bewehrung wird vorgegeben, voreingestellt ist die konstruktive "
                          "Mindestbewehrung 4 Ø12 (je Ecke ein Stab, Ø ≥ 12 mm, DIN EN 1992-1-1/NA:2013-04, 9.5.2), "
                          "beim Kreisquerschnitt 6 Ø12. "
                          "Reicht sie nicht aus, nennt das Programm die erforderliche Bewehrung.")
            modus = "auto" if ss["e_modus"] == _BEW_BEM else "fix"
            frei = modus == "fix"
            w_bue, w_dl, w_n = st.columns(3)
            bue = w_bue.selectbox("Bügel Ø (mm)", [6, 8, 10, 12], key="e_bue")
            if frei:
                dl = w_dl.selectbox("Längsstab Ø (mm)", nk.STAB_D, key="e_dl")
                n = w_n.selectbox("Anzahl Stäbe (min. 4, Kreis min. 6)", nk.STAB_N, key="e_n")
                d1 = st.number_input("Achsabstand d1 (mm), 0 = aus c_nom", min_value=0.0, max_value=200.0,
                                     step=1.0, key="e_d1",
                                     help="0: d1 = c_nom + Bügel-Ø + Stab-Ø/2.")
            else:                         # Bemessung: Stäbe wählt das Programm, Eingabefelder ausblenden
                dl, n, d1 = ss["e_dl"], ss["e_n"], 0.0
                w_dl.markdown("Längsstab Ø und Anzahl  \n**werden bemessen**")
                st.caption("d1 = c_nom + Bügel-Ø + Stab-Ø/2 für den gewählten Stab.")
        with k_deck:
            st.markdown("**Betondeckung** (DIN EN 1992-1-1:2025-09, 6.5)")
            expo_sel = st.selectbox("Expositionsklasse", _EXPO, key="e_expo",
                                    help="c_nom = c_min + Δc_dev (6.1), c_min = max(c_min,dur; c_min,b; 10 mm) (6.2). "
                                         "„manuell“: c_nom unten selbst eingeben.")
            von_hand = expo_sel == nk.MANUELL
            verfahren = st.selectbox("Verfahren für c_min,dur", nk.VERFAHREN, key="e_verfahren", disabled=von_hand)
            erc = st.selectbox("Expositionswiderstandsklasse (Zahl hinter XRC/XRDS)", nk.ERC_KLASSEN, key="e_erc",
                               disabled=von_hand or verfahren != nk.VERFAHREN_ERC,
                               help="Tabelle 6.3 (XC) / 6.4 (XD, XS). Hängt vom festgelegten Beton ab (EN 206).")
            skl = st.selectbox("Anforderungsklasse (Anhang P)", nk.S_KLASSEN, key="e_skl",
                               disabled=von_hand or verfahren != nk.VERFAHREN_P,
                               help="Tabelle P.2. Empfohlen: S4 bei 50 Jahren (Tabelle P.1).")
            nd = st.selectbox("Geplante Nutzungsdauer (Jahre)", nk.NUTZUNGSDAUER, key="e_nd", disabled=von_hand)
            dcdev = st.selectbox("Vorhaltemaß Δc_dev (Tabelle 6.7)", list(nk.DC_DEV_FAELLE), key="e_dcdev",
                                 disabled=von_hand)
            c_hand = st.number_input("Nennbetondeckung c_nom (mm), nur bei „manuell“", min_value=10.0, max_value=80.0,
                                     step=1.0, key="e_c_hand", disabled=not von_hand)
            deck = None if von_hand else dict(expo=expo_sel, verfahren=verfahren, erc=erc, sklasse=skl, nd=nd,
                                              dc_dev_fall=dcdev)
            if deck is None:
                c = c_hand
            else:
                try:
                    dk = nk.betondeckung(d_bue=bue, **deck)
                    c = dk["c_nom"]
                    st.caption(f"c_min,dur = {dk['c_min_dur']:g}, c_min,b = {dk['c_min_b']:g} → c_min = {dk['c_min']:g}; "
                               f"Δc_dev = {dk['dc_dev']:g} → **c_nom = {c:g} mm**")
                except ValueError as ex:
                    st.error(str(ex))
                    st.stop()
    if modus == "auto":
        d1 = 0.0
    bewehrung_zeile()


def bewehrung_zeile(hinweis=False, nur_deckung=False):
    """Eine Zeile mit den aktuellen Werten aus „Bewehrung und Betondeckung“."""
    expo = st.session_state["e_expo"]
    if nur_deckung:
        z = f"Bügel Ø{bue} · c_nom = {c:g} mm ({expo}) · Bewehrung fest 4 Ø12 wie mb"
    else:
        bew = f"{n} Ø{dl}" if modus == "fix" else "wird bemessen"
        z = f"Bewehrung {bew} · Bügel Ø{bue} · c_nom = {c:g} mm ({expo})" + (f" · d1 = {d1:g} mm" if d1 else "")
    st.caption(z + (" — einstellen im Tab „Bewehrte Stütze“" if hinweis else ""))


# ---------------------------------------------------------------------------
# Seiten
# ---------------------------------------------------------------------------
def seite_bewehrt():
    st.caption("Nennkrümmungsverfahren (Anhang O.7)")
    bewehrung_eingaben()
    tab1, tab2 = st.tabs(["Einzelberechnung", "Varianten"])

    with tab1:
        form = st.radio("Querschnitt", ["Rechteck", "Kreis"], key="bew_form", horizontal=True)
        kreis = form == "Kreis"
        c1, c2, c3, c4 = st.columns(4)
        if kreis:
            b = h = c1.number_input("Durchmesser D (cm)", min_value=15.0, max_value=200.0, step=1.0, key="bew_D")
        else:
            b = c1.number_input("Breite b (cm)", min_value=10.0, max_value=200.0, step=1.0, key="bew_b")
            h = c2.number_input("Höhe h (cm)", min_value=10.0, max_value=200.0, step=1.0, key="bew_h")
        N = c3.number_input("Charakt. Normalkraft N_k (kN)", min_value=1.0, max_value=100000.0, step=1.0, key="bew_N")
        e0 = c4.number_input("Lastausmitte e0 (cm)", min_value=0.0, max_value=100.0, step=0.5, key="bew_e0")
        n_k = n
        if kreis and modus == "fix" and int(n) < nk.N_MIN_KREIS:
            n_k = nk.N_MIN_KREIS
            st.caption(f"Kreis: konstruktive Mindestbewehrung {nk.N_MIN_KREIS} Ø12, gerechnet mit "
                       f"{nk.N_MIN_KREIS} Ø{dl} (Anzahl unter „Bewehrung und Betondeckung“ ändern).")
        if st.button("Berechnen 🚀", type="primary"):
            try:
                kw = basis(l0, fck, phi, c, bue, modus, dl, n_k, d1, deck)
                kw["e0_cm"] = e0
                if kreis:
                    kw["form"] = "kreis"
                G = eigenlast(b, h, l_sys, kreis)
                g_formel = f"π·{h:g}²/4·{l_sys:g}·25" if kreis else f"{b:g}·{h:g}·{l_sys:g}·25"
                st.caption(f"N_Ed = 1,5 · {N:g}" + (f" + 1,35 · {G:.2f} (G_k = {g_formel})" if mit_g else "")
                           + f" = {ned(N, b, h, l_sys, kreis):.2f} kN")
                E = nk.berechne(b, h, N_Ed_kN=ned(N, b, h, l_sys, kreis), **kw)
                ausg = nk.ausgabe(E)
                datei = f"bewehrte_stuetze_D{h:g}.pdf" if kreis else f"bewehrte_stuetze_{b:g}x{h:g}.pdf"
                pdf_knopf(lambda: pdf_export.pdf_bericht(
                    "Bewehrte Stütze", UNTERTITEL,
                    ([abb.png_system(E)] if abb is not None else []) + [ausg] + ([abb.png_nm(E)] if abb is not None else []),
                    pdf_notizen(True, [last_text(N, b, h, kreis)], n_st=n_k)), datei, "pdf_bew")
                if abb is not None:
                    abb.zeige_system(st, E)
                html(ausg)
                if abb is not None:
                    abb.zeige_bewehrt(st, E)
                else:
                    st.warning(f"N–M-Diagramm nicht verfügbar ({_ABB_FEHLER}). Prüfe, ob abbildungen.py im Ordner liegt "
                               "und in requirements.txt matplotlib steht.")
            except ValueError as ex:
                html(nk._box("rot", f"❌ Eingabefehler: {ex}"))
            except Exception as ex:
                html(nk._box("rot", f"❌ {type(ex).__name__}: {ex}"))

    with tab2:
        text = varianten_eingabe(_start([(20, 20, 381.5, 0), (20, 20, 297.2, 2), (25, 25, 620.4, 0),
                                         (25, 25, 501.4, 2.5), (30, 30, 888.2, 0), (30, 30, 722.8, 3)]), "bew_var")
        if st.button("Varianten rechnen 📋"):
            v_html = nk.varianten_html(zeilen_ned(text, l_sys), basis(l0, fck, phi, c, bue, modus, dl, n, d1, deck))
            pdf_knopf(lambda: pdf_export.pdf_bericht(
                "Varianten – bewehrte Stützen", UNTERTITEL, [v_html],
                pdf_notizen(True),
                querformat=True), "varianten_bewehrt.pdf", "pdf_bew_var", label="📄 Tabelle als PDF speichern")
            if pdf_export is not None:
                with st.spinner("PDF mit allen Varianten wird erstellt …"):
                    alle_bew = teile_alle_bewehrt(text)
                pdf_knopf(lambda: pdf_export.pdf_bericht("Bewehrte Stützen: alle Varianten", UNTERTITEL, alle_bew,
                                                         pdf_notizen(True)),
                          "alle_varianten_bewehrt.pdf", "pdf_bew_alle", label="📄 Alle Varianten mit Rechenweg als PDF speichern")
            html(v_html)


def seite_unbewehrt():
    st.caption("Vereinfachtes Verfahren (Abschnitt 14.4.5.2)")
    u1, u2 = st.tabs(["Einzelberechnung", "Varianten"])
    with u1:
        a1, a2, a5, a6 = st.columns(4)
        ub_b = a1.number_input("Breite b (cm)", min_value=10.0, max_value=200.0, step=5.0, key="ub_b")
        ub_h = a2.number_input("Höhe h (cm)", min_value=10.0, max_value=200.0, step=5.0, key="ub_h")
        ub_e0 = a5.number_input("Ausmitte e0 (cm)", min_value=0.0, max_value=100.0, step=0.5, key="ub_e0")
        ub_N = a6.number_input("Charakt. Normalkraft N_k (kN)", min_value=1.0, max_value=100000.0, step=10.0, key="ub_N")
        st.caption(f"Aus der Seitenleiste: l₀ = {nk.fmt(l0, 2)} m, Beton {ub.fck_klasse(fck)}, φ_eff,b = {nk.fmt(phi, 2)}")
        if st.button("Berechnen 🚀", type="primary", key="ub_run"):
            try:
                ub_r = ub.rechne_unbewehrt(ub_b, ub_h, l0, fck, ub_e0, ned(ub_N, ub_b, ub_h, l_sys), phi_ef=phi)
                ub_r["system"] = system
                ub_ausg = ub.ausgabe_unbewehrt(ub_r)
                pdf_knopf(lambda: pdf_export.pdf_bericht(
                    "Unbewehrte Stütze", "DIN EN 1992-1-1:2025-09, Abschnitt 14.4.5.2",
                    ([abb.png_system_unbew(ub_r)] if abb is not None else []) + [ub_ausg],
                    pdf_notizen(False, [last_text(ub_N, ub_b, ub_h)])),
                    f"unbewehrte_stuetze_{ub_b:g}x{ub_h:g}.pdf", "pdf_unb")
                if abb is not None:
                    abb.zeige_system_unbew(st, ub_r)
                html(ub_ausg)
            except Exception as ex:
                html(nk._box("rot", f"❌ Eingabefehler: {ex}"))
    with u2:
        ub_text = varianten_eingabe(_start([(20, 20, 188.0, 0), (20, 20, 118.5, 2), (25, 25, 341.8, 0),
                                            (25, 25, 227.9, 2.5), (30, 30, 537.7, 0), (30, 30, 372.3, 3)]), "ub_var")
        if st.button("Varianten rechnen 📋", key="ub_var_btn"):
            ub_v_html = ub.varianten_unbewehrt(zeilen_ned(ub_text, l_sys), l0, fck, phi_ef=phi)
            pdf_knopf(lambda: pdf_export.pdf_bericht(
                "Varianten – unbewehrte Stützen", "DIN EN 1992-1-1:2025-09, Abschnitt 14.4.5.2", [ub_v_html],
                pdf_notizen(False),
                querformat=True), "varianten_unbewehrt.pdf", "pdf_unb_var", label="📄 Tabelle als PDF speichern")
            if pdf_export is not None:
                with st.spinner("PDF mit allen Varianten wird erstellt …"):
                    alle_unb = teile_alle_unbewehrt(ub_text)
                pdf_knopf(lambda: pdf_export.pdf_bericht("Unbewehrte Stützen: alle Varianten",
                                                         "DIN EN 1992-1-1:2025-09, Abschnitt 14.4.5.2", alle_unb,
                                                         pdf_notizen(False)),
                          "alle_varianten_unbewehrt.pdf", "pdf_unb_alle", label="📄 Alle Varianten mit Rechenweg als PDF speichern")
            html(ub_v_html)


def seite_vergleich():
    bewehrung_zeile(hinweis=True)
    vergleich.seite(l0, fck, phi, c, bue, int(dl), int(n), d1, c_kr=float(c_kr), system=system)


def seite_mb():
    st.caption("Die sechs mb-BauStatik-Positionen (4 Ø12, N_Ed aus mb), nachgerechnet mit den Formeln von 2011 "
               "und φ_eff,b = 0.")
    bewehrung_zeile(hinweis=True, nur_deckung=True)
    mb_neu = nk.mb_vergleich_html(l0_m=l0, fck=fck, c_nom_mm=c, d_bue_mm=float(bue), phi_ef=0.0)
    if st.button("Vergleich mit mb-Ausdruck 📊"):
        html(nk.mb_vergleich_as_html())
    html(mb_neu)
    pdf_knopf(lambda: pdf_export.pdf_bericht(
        "Vergleich mit dem mb-Ausdruck", "mb BauStatik S401.de ↔ dieses Programm",
        [nk.mb_vergleich_as_html(), mb_neu],
        [f"Knicklänge l<sub>0</sub> = {nk.fmt(l0, 2)} m · Beton {ub.fck_klasse(fck)} · "
         f"c<sub>nom</sub> = {nk.fmt(c, 0)} mm · Bügel Ø{int(bue)} · φ<sub>eff,b</sub> = 0 (wie mb)"],
        querformat=True), "vergleich_mb.pdf", "pdf_mb")


# Haupt-Tabs groß und farbig, Unter-Tabs normal
st.markdown("""<style>
div[data-testid="stTabs"] [role="tab"] {
    padding: 0.55rem 1.1rem; margin-right: 0.35rem; border-radius: 0.5rem 0.5rem 0 0;
    background: rgba(128, 128, 128, 0.10); border: 1px solid rgba(128, 128, 128, 0.25); border-bottom: none;
}
div[data-testid="stTabs"] [role="tab"] p { font-size: 1.15rem; font-weight: 600; }
div[data-testid="stTabs"] [role="tab"][aria-selected="true"] { background: rgba(192, 57, 43, 0.12); }
div[data-testid="stTabs"] div[data-testid="stTabs"] [role="tab"] {
    padding: 0.25rem 0.6rem; margin-right: 0; border: none; background: none;
}
div[data-testid="stTabs"] div[data-testid="stTabs"] [role="tab"] p { font-size: 1rem; font-weight: 400; }
div[data-testid="stTabs"] div[data-testid="stTabs"] [role="tab"][aria-selected="true"] { background: none; }
</style>""", unsafe_allow_html=True)

t_bew, t_unb, t_vg = st.tabs(["🟥 Bewehrte Stütze", "🟦 Unbewehrte Stütze", "⚖️ Vergleich"])
with t_bew:
    seite_bewehrt()
with t_unb:
    seite_unbewehrt()
with t_vg:
    seite_vergleich()
