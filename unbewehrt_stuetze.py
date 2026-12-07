"""Unbewehrte Stütze nach DIN EN 1992-1-1:2025-09, Abschnitt 14."""
import math
import re

from nennkruemmung_stuetze import _box, _html_tabelle, _karte, _tabelle, fmt

FCK_MAX_UNBEW = 55.0   # DIN EN 1992-1-1:2025-09, 14.4.5.2 (1): unbewehrter Beton mit f_ck < 55 MPa
LAM_LIM = 86.0      # EC2:2025-09, 14.4.5.1(5): für unbewehrte Ortbetonwände; für Stützen keine eigene Grenze genannt
ALPHA_CC = 0.85     # f_cd = α·f_ck/γ_C  (bewusst 0,85 gewählt; EC2:2025: η_cc·k_tc, k_tc = 1,0 oder 0,85)
KC_PL = 0.8         # EC2:2025-09, Gl. (14.1): f_cd,pl = k_c,pl · f_cd, k_c,pl = 0,8 (NDP)
GAMMA_C = 1.5
_FCK_CUBE = {8: 10, 12: 15, 16: 20, 20: 25, 25: 30, 30: 37, 35: 45, 40: 50, 45: 55, 50: 60, 55: 67}


def fck_klasse(fck):
    """Name der Festigkeitsklasse, z. B. 25 -> 'C25/30', 30 -> 'C30/37', 40 -> 'C40/50'."""
    f = int(round(fck))
    return f"C{f}/{_FCK_CUBE.get(f, f + 5)}"


def rechne_unbewehrt(b_cm, h_cm, l0_m, fck, e0_cm, N_Ed_kN, phi_ef=0.0):
    """Unbewehrte Stütze nach DIN EN 1992-1-1:2025-09, 14.2 und 14.4.5.2 (Gl. 14.1, 14.10, 14.11, 14.12):
    e_tot = e0 + l0/400, f_cd,pl = 0,8·(0,85·f_ck/1,5), Φ nach Gl. (14.11) mit φ_eff."""
    if min(b_cm, h_cm, l0_m) <= 0:
        raise ValueError("b, h und l0 müssen größer als 0 sein.")
    if N_Ed_kN <= 0:
        raise ValueError("N_Ed muss größer als 0 sein.")
    if fck >= FCK_MAX_UNBEW:
        raise ValueError("Das vereinfachte Verfahren nach DIN EN 1992-1-1:2025-09, 14.4.5.2 (1) gilt nur für "
                         "unbewehrten Beton mit f_ck < 55 N/mm².")
    l0_cm = l0_m * 100.0
    i_cm = h_cm / math.sqrt(12.0)
    lam = l0_cm / i_cm
    etot_cm = e0_cm + l0_cm / 400.0
    fcd = ALPHA_CC * fck / GAMMA_C
    fcd_pl = KC_PL * fcd
    x, lh = etot_cm / h_cm, l0_cm / h_cm
    zaehler = 1.0 - (2.1 + 0.02 * lh) * x
    nenner = 1.0 + lh ** 2 * (0.9 + 6.0 * x) * ((0.8 + phi_ef) / 1000.0) * (fcd_pl / 20.0) ** 0.6
    theta_roh = zaehler / nenner
    theta = max(0.0, theta_roh)
    A_m2 = (b_cm / 100.0) * (h_cm / 100.0)
    N_Rd_MN = A_m2 * fcd_pl * theta
    N_Rd_kN = N_Rd_MN * 1000.0
    ausn = N_Ed_kN / N_Rd_kN if N_Rd_kN > 0 else float("inf")
    return dict(b=b_cm, h=h_cm, l0=l0_m, fck=fck, e0=e0_cm, N_Ed=N_Ed_kN, i=i_cm, lam=lam,
                etot=etot_cm, theta_roh=theta_roh, theta=theta, fcd_pl=fcd_pl, fcd=fcd,
                lh=lh, x=x, zaehler=zaehler, nenner=nenner,
                N_Rd_MN=N_Rd_MN, N_Rd=N_Rd_kN, ausn=ausn, phi_ef=phi_ef,
                ok=(N_Rd_kN > 0 and round(N_Ed_kN / N_Rd_kN * 100.0, 2) <= 100.01),
                lam_ok=lam <= LAM_LIM)


def ausgabe_unbewehrt(r):
    if r["ok"]:
        status = _box("gruen", f"✅ Tragfähigkeit nachgewiesen: N<sub>Ed</sub> ≤ N<sub>Rd</sub> "
                               f"(Ausnutzung: {fmt(r['ausn'] * 100, 1)} %)")
    else:
        status = _box("rot", f"⚠️ Die Einwirkung N<sub>Ed</sub> ({fmt(r['N_Ed'], 1)} kN) ist größer als der "
                             f"Widerstand N<sub>Rd</sub> ({fmt(r['N_Rd'], 1)} kN).<br>➔ "
                             f"<b>Die Stütze kann nicht unbewehrt ausgeführt werden!</b> "
                             f"(Ausnutzung: {fmt(r['ausn'] * 100, 1)} %)")
    titel = "📊 Ergebnisse unbewehrte Stütze (DIN EN 1992-1-1:2025-09, 14.4.5.2)"

    def kz(x):                                     # Zahl ohne überflüssige Nullen
        return f"{x:g}".replace(".", ",")

    def kz1(x):                                    # mindestens eine Nachkommastelle (2,0)
        t = f"{x:g}"
        return (t if "." in t else t + ".0").replace(".", ",")

    b, h, l0cm = r["b"], r["h"], r["l0"] * 100.0
    fcd, fcd_pl, phi = r["fcd"], r["fcd_pl"], r["phi_ef"]
    lh, x = r["lh"], r["x"]
    Z = []
    Z += [("H", "Eingang"),
          ("Normalkraft N<sub>Ed</sub>", f"{fmt(r['N_Ed'], 1)} kN"),
          ("Querschnitt b × h / Knicklänge l<sub>0</sub>", f"{fmt(b, 0)} × {fmt(h, 0)} cm / {fmt(r['l0'])} m"),
          ("Beton", f"<b>{fck_klasse(r['fck'])}</b> (f<sub>ck</sub> = {fmt(r['fck'], 0)} N/mm²)"),
          ("Effektive Kriechzahl φ<sub>eff</sub>", kz1(phi))]
    Z += [("H", "Baustoffkennwerte"),
          ("f<sub>cd</sub> = α<sub>cc</sub>·f<sub>ck</sub>/γ<sub>C</sub>", f"{kz(ALPHA_CC)} · {kz(r['fck'])} / {kz(GAMMA_C)}",
           f"{fmt(fcd, 3)} MN/m²"),
          ("f<sub>cd,pl</sub> = k<sub>c,pl</sub>·f<sub>cd</sub>  (Gl. 14.1)", f"{kz(KC_PL)} · {fmt(fcd, 3)}",
           f"{fmt(fcd_pl, 3)} MN/m²")]
    Z += [("H", "Schlankheit"),
          ("l<sub>0</sub> = β·l", "als Knicklänge eingegeben", f"{kz(l0cm)} cm"),
          ("i = h/√12", f"{kz(h)} / √12", f"{fmt(r['i'], 3)} cm"),
          ("λ = l<sub>0</sub>/i", f"{kz(l0cm)} / {fmt(r['i'], 3)}", fmt(r["lam"], 2)),
          (f"Vergleich mit λ ≤ {fmt(LAM_LIM, 0)} (für Wände, 14.4.5.1 (5))",
           f"{fmt(r['lam'], 2)} {'≤' if r['lam_ok'] else '&gt;'} {fmt(LAM_LIM, 0)}",
           "liegt darunter" if r["lam_ok"] else "liegt darüber")]
    Z += [("H", "Gesamtausmitte"),
          ("e<sub>i</sub> = l<sub>0</sub>/400", f"{kz(l0cm)} / 400", f"{fmt(l0cm / 400.0, 3)} cm"),
          ("e<sub>tot</sub> = e<sub>0</sub> + e<sub>i</sub>", f"{fmt(r['e0'], 1)} + {fmt(l0cm / 400.0, 3)}", f"{fmt(r['etot'], 3)} cm"),
          ("l<sub>0</sub>/h", f"{kz(l0cm)} / {kz(h)}", kz(round(lh, 4))),
          ("e<sub>tot</sub>/h", f"{fmt(r['etot'], 3)} / {kz(h)}", fmt(x, 5))]
    zae = f"1 − (2,1 + 0,02 · {kz(round(lh, 4))}) · {fmt(x, 5)}"
    nen = (f"1 + {kz(round(lh, 4))}² · (0,9 + 6 · {fmt(x, 5)}) · (0,8 + {kz1(phi)})/1000 · ({fmt(fcd_pl, 3)}/20)<sup>0,6</sup>")
    Z += [("H", "Abminderungsbeiwert Φ  (Gl. 14.11)"),
          ("Zähler = 1 − (2,1 + 0,02·l<sub>0</sub>/h)·e<sub>tot</sub>/h", zae, fmt(r["zaehler"], 4)),
          ("Nenner = 1 + (l<sub>0</sub>/h)²·(0,9 + 6·e<sub>tot</sub>/h)·(0,8 + φ<sub>eff</sub>)/1000·(f<sub>cd,pl</sub>/20)<sup>0,6</sup>",
           nen, fmt(r["nenner"], 4)),
          ("Φ = Zähler/Nenner", f"{fmt(r['zaehler'], 4)} / {fmt(r['nenner'], 4)}",
           f"<b>{fmt(r['theta'], 3)}</b>" + ("" if r["theta_roh"] >= 0 else " (negativ → 0)"))]
    Z += [("H", "Maximale Tragfähigkeit"),
          ("N<sub>Rd</sub> = b·h·f<sub>cd,pl</sub>·Φ  (Gl. 14.10)",
           f"{fmt(b / 100, 2)} · {fmt(h / 100, 2)} · {fmt(fcd_pl, 3)} · {fmt(r['theta'], 3)}", f"{fmt(r['N_Rd_MN'], 4)} MN"),
          ("<b>N<sub>Rd</sub></b> in kN", f"{fmt(r['N_Rd_MN'], 4)} · 1000",
           f'<b style="color:#28a745;font-size:1.2em;">{fmt(r["N_Rd"], 1)} kN</b>'),
          ("Ausnutzung N<sub>Ed</sub>/N<sub>Rd</sub>", f"{fmt(r['N_Ed'], 1)} / {fmt(r['N_Rd'], 1)}",
           f"<b>{fmt(r['ausn'] * 100, 1)} %</b>")]
    return _karte(f'<h3 style="margin-top:0;">{titel}</h3>{_tabelle(Z)}{status}')


def _zahl(t):
    return float(t.replace(",", "."))


def varianten_unbewehrt(text, l0_m, fck_std, phi_ef=0.0):
    kopf = ["b×h [cm]", "Beton", "e<sub>0</sub> [cm]", "λ", "Φ", "N<sub>Ed</sub> [kN]",
            "N<sub>Rd</sub> [kN]", "Ausnutzung", "Nachweis"]
    zeilen, anzahl = [], 0
    for nr, zeile in enumerate(text.splitlines(), 1):
        zeile = zeile.strip()
        if not zeile or zeile.startswith("#"):
            continue
        anzahl += 1
        try:
            t = [x for x in re.split(r"[;\s]+", zeile) if x]
            if len(t) not in (3, 4, 5):
                raise ValueError("erwartet: b h N_Ed [fck [e0]]")
            b, h, N = _zahl(t[0]), _zahl(t[1]), _zahl(t[2])
            fck = _zahl(t[3]) if len(t) >= 4 else fck_std
            e0 = _zahl(t[4]) if len(t) == 5 else 0.0
            r = rechne_unbewehrt(b, h, l0_m, fck, e0, N, phi_ef=phi_ef)
            zeilen.append([f"{fmt(b, 0)}×{fmt(h, 0)}", fck_klasse(fck), fmt(e0, 1), fmt(r["lam"], 1),
                           fmt(r["theta"], 3), fmt(N, 2), fmt(r["N_Rd"], 2),
                           f"{fmt(r['ausn'] * 100, 2)} %", "✅ erfüllt" if r["ok"] else "⚠️ nicht erfüllt"])
        except Exception as ex:
            zeilen.append(f"Zeile {nr}: „{zeile}“ → ❌ {ex}")
    if anzahl == 0:
        return _box("gelb", "Keine Varianten eingegeben (Format je Zeile: b h N_Ed [fck [e0]]).")
    return _karte('<h3 style="margin-top:0;">📋 Varianten (unbewehrt)</h3>'
                  + _html_tabelle(kopf, zeilen, links=(0,), status=8), farbe="#17a2b8")
