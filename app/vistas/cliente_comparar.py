"""3 · Comparar alternativas: pocas cifras comparables, con su estado; el detalle después."""
import lib
import gestion
import numpy as np
import pandas as pd
import streamlit as st

advanced = st.session_state.get("modo") == "Avanzado"
lib.header("Comparar alternativas", "Las mismas cifras para cada alternativa o escenario guardado")
gestion.banner()
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")
c = st.columns([2, 1, 2])
what = c[0].radio("Comparar", ["Alternativas predefinidas", "Escenarios guardados"], horizontal=True, key="cmp:what")
year = int(lib.sticky(c[1].selectbox, "Año", "cli:year", options=[2025, 2030, 2035, 2045, 2055], index=3))
sc_d = c[2].selectbox("Crecimiento turístico (alternativas predefinidas)", lib.scenarios(), format_func=lambda x: lib.SCENARIO_LABEL.get(x, x),
                      key="cmp:sc")

items = []
if what == "Alternativas predefinidas":
    for a in tb.menu_ids:
        items.append((tb.preset_label(a), {"preset": a, "cfg": tb.preset(a), "family": tb.preset_family(a), "tests": {},
                                                          "sc": sc_d, "name": a}, None))
else:
    for s in gestion.list_scenarios():
        sol = s.get("solucion") or {"preset": "1-MP", "cfg": tb.preset("1-MP"), "family": "1", "tests": {}, "sc": s.get("sc", "base"), "name": s["nombre"]}
        f = s.get("flota")
        if f:
            f = dict(f, key=tuple(tuple(x) for x in f["key"]))
        items.append((s["nombre"], sol, f))

rows, details = [], {}
with st.spinner("Simulando cada alternativa…"):
    for name, sol, f in items:
        k = gestion.key_results(sol, f, year)
        details[name] = k
        cov = k["coverage"]
        complete = not k["lines_missing"] and k["plan"].status != "inviable"
        pct = lambda x: f"{x:.0%}".replace(".", ",") if complete and x == x else "—"     # solo con cobertura completa
        rows.append({"Alternativa": name, "Estado": lib.STATUS_LABEL[k["plan"].status],
                     "Cobertura de la simulación": "completa" if complete else
                     (f"parcial: {cov:.0%} de la carga simulada".replace(".", ",") if cov == cov and cov > 0 else "sin simular" + (" (faltan datos de diseño)" if advanced else "")),
                     f"Carga {year} (t)": k["demand_p50"], "Buques": sum(k["fleet"].values()) if complete and k["fleet"] else np.nan,
                     "Días hasta el patio": k["e2e_mean"] if complete else np.nan, "Carga en plazo": pct(k["comp"]),
                     "Intervalos > autonomía": pct(k["pgap"]),
                     "CapEx inicial (M USD)": k["costs"]["capex"] / 1e6, f"OpEx {year} (M USD)": k["costs"]["opex"] / 1e6,
                     "Costes con dato": f'{k["costs"]["n_ok"]} de {k["costs"]["n"]} líneas',
                     "Coste por tonelada": "pendiente (B5)", "TIR / DSCR": "pendiente (B5)",
                     "Emisiones": "pendiente (B6)"})
df = pd.DataFrame(rows)
if not advanced:      # de cara al cliente: sin datos que faltan ni bloques en preparación (Javi 14/12/2026)
    df = df.drop(columns=["Costes con dato", "CapEx inicial (M USD)", f"OpEx {year} (M USD)", "Coste por tonelada", "TIR / DSCR", "Emisiones"])
lib.grid(lib.table(df, {f"Carga {year} (t)": 0, "Buques": 0, "Días hasta el patio": 1, "CapEx inicial (M USD)": 1, f"OpEx {year} (M USD)": 2}))
st.markdown('<div class="gls-note"><b>No es un ranking.</b> Solo se pueden comparar las alternativas con cobertura completa'
            + ('; para decidir, hacen falta costes (B4), resultados financieros (B5) y emisiones (B6)' if advanced else
               '; la comparación económica y ambiental se presentará en la siguiente fase') + '. Las alternativas con cobertura parcial tienen '
            + ('islas sin simular por falta de datos de diseño (terminal nueva, buque nuevo, hub, feeder): sus cifras de sistema quedan en blanco '
               'para no compararlas con las completas. CapEx y OpEx (lente de sistema, sin transferencias) quedan en blanco mientras falte '
               'algún coste unitario o cantidad: ver «B4 · Costes». ' if advanced else
               'islas que se simularán en la siguiente versión del modelo: sus cifras de sistema quedan en blanco para no compararlas con las '
               'completas. ') + 'Valores medios del año con la '
            'demanda P50; flota y calendario del registro salvo en los escenarios guardados con flota de B3.</div>', unsafe_allow_html=True)

lib.label("Detalle por isla")
pick = st.selectbox("Alternativa", list(details), key="cmp:pick")
k = details[pick]
st.markdown(lib.cards([lib.card(lib.ISLAND_LABEL[i], lib.fmt(v, 1), "días hasta el patio", [], lib.ISLAND_COLOR[i])
                       for i, v in k["e2e_by_island"].items()], 4), unsafe_allow_html=True)
lib.label("Cómo leer esta alternativa")
gestion.show_diagnostics(gestion.diagnostics(k))
