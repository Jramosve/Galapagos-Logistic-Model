import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import pandas as pd
import streamlit as st

import lib

lib.header("Variables del modelo",
           "Qué hace cada bloque y con qué datos trabaja. Punto de partida para cualquiera que entre en el modelo.")
d, blocks = lib.variables_dictionary()

st.markdown("""
El modelo encadena siete bloques. Cada uno responde a una pregunta y pasa sus resultados al siguiente; ninguno
modifica los datos de otro. Todas las cifras viven en un registro único, con su fuente y su estado.
""")

chips = []
for b in blocks.itertuples():
    if b.block == "CHK":
        continue
    on = b.status == "Operativo"
    chips.append(f'<div style="flex:1;border-top:3px solid {lib.NAVY if on else "#C9D3DE"};padding:6px 8px 4px 0">'
                 f'<div style="font-weight:700;color:{lib.NAVY}">{b.block} · {b.name}</div>'
                 f'<div style="font-size:.78rem;color:#4A5A6E;line-height:1.3">{b.question}</div>'
                 f'<div style="font-size:.72rem;margin-top:4px;color:{lib.GREEN if on else "#8A9BB0"};font-weight:600">{b.status}</div></div>')
st.markdown('<div style="display:flex;gap:14px;margin:6px 0 18px 0">' + "".join(chips) + "</div>", unsafe_allow_html=True)

st.subheader("Cómo leer las tablas")
st.markdown("""
- **Valor**: el que usa el caso base. **Rango**: mínimo y máximo cuando se conoce la incertidumbre.
- **Estado**: *verificado* (dato publicado o medido), *estimado* (calculado a partir de datos, con método),
  *supuesto* (hipótesis o criterio de diseño, a confirmar).
- **Lo fija**: *Cliente (escenario)* son los parámetros que decide el cliente (requisitos de servicio, escenarios);
  el resto los fija ALG.
- Un dato que falta aparece como «—»: el modelo no lo rellena nunca con un valor inventado.
""")

import gestion
from gls.config.variables import CATEGORIES, classify, load_groups

lib.label("Editar los datos")
st.markdown("Todos los valores se pueden cambiar aquí. Al pulsar **Aplicar cambios**, el modelo entero (demanda, red, operación, "
            "resumen y comparación) se recalcula con ellos. Los cambios viven en esta sesión y se guardan con el escenario; para "
            "llevarlos al código base, **descarga el Excel de cambios** y pásamelo.")
raw = lib.raw_registry("base")
edits = dict(st.session_state.get(lib.EDITS_KEY, {}))
groups = load_groups()
rows = []
for p_ in raw.params:
    c_ = classify(p_.id, groups) or {"block": "?", "group": "Sin clasificar", "order": 999, "categoria": ""}
    e = edits.get(p_.id, {})
    rows.append({"Categoría": c_.get("categoria", ""), "Bloque": c_["block"], "Grupo": c_["group"], "Variable": p_.name or p_.id,
                 "Valor": e.get("base", p_.base), "Bajo": e.get("low", p_.low), "Alto": e.get("high", p_.high),
                 "Unidad": lib.UNIT_LABEL.get(p_.unit, p_.unit), "Estado": e.get("status", p_.status),
                 "Fuente": e.get("source", p_.source), "Notas": e.get("notes", p_.notes),
                 "Lo fija": lib.WHO.get(p_.editable_by, p_.editable_by), "Cambiado": "sí" if p_.id in edits else "", "Id": p_.id})
full = pd.DataFrame(rows)
full[["Valor", "Bajo", "Alto"]] = full[["Valor", "Bajo", "Alto"]].apply(pd.to_numeric, errors="coerce")    # vacío, no «None»

cat_n = d["categoria"].value_counts()
st.markdown("Los datos se agrupan en cuatro categorías visibles (**Demanda, Operación, CapEx y OpEx**) y una de "
            "**Calibración y ajustes**, que reproduce la operación actual y no se toca al comparar alternativas: "
            + " · ".join(f"{k} {int(cat_n.get(k, 0))}" for k in CATEGORIES) + " (una serie anual cuenta como una).")
c = st.columns([3, 2, 2, 2, 1])
q = c[0].text_input("Buscar variable", placeholder="p. ej. turistas, gabarra, distancia, San Cristóbal…")
cat = c[1].multiselect("Categoría", list(CATEGORIES), default=[k for k in CATEGORIES if k != "Calibración y ajustes"],
                       placeholder="Todas")
blk = c[2].multiselect("Bloque", sorted(full["Bloque"].unique()), placeholder="Todos")
est = c[3].multiselect("Estado", ["verificado", "estimado", "supuesto"], default=[], placeholder="Todos")
only_changed = c[4].checkbox("Solo cambiados")
f = full
if q:
    f = f[f["Variable"].str.contains(q, case=False, na=False) | f["Id"].str.contains(q, case=False, na=False)
          | f["Grupo"].str.contains(q, case=False, na=False)]
if cat:
    f = f[f["Categoría"].isin(cat)]
if blk:
    f = f[f["Bloque"].isin(blk)]
if est:
    f = f[f["Estado"].isin(est)]
if only_changed:
    f = f[f["Cambiado"] == "sí"]

m = st.columns(4)
m[0].metric("Variables", lib.fmt(len(f)), f"de {len(full)}", delta_color="off", delta_arrow="off")
for col, s_ in zip(m[1:], ["verificado", "estimado", "supuesto"]):
    col.metric(s_.capitalize(), lib.fmt(int((f["Estado"] == s_).sum())))

ed = st.data_editor(
    f.assign(_c=f["Categoría"].map({k: i for i, k in enumerate(CATEGORIES)})).sort_values(["_c", "Bloque", "Grupo", "Variable"]).drop(columns="_c"), key="ed:registro", hide_index=True, width="stretch", height=560,
    disabled=["Categoría", "Bloque", "Grupo", "Variable", "Unidad", "Lo fija", "Cambiado", "Id"],
    column_config={"Valor": st.column_config.NumberColumn(format="%.4g"), "Bajo": st.column_config.NumberColumn(format="%.4g"),
                   "Alto": st.column_config.NumberColumn(format="%.4g"),
                   "Estado": st.column_config.SelectboxColumn(options=["verificado", "estimado", "supuesto"]),
                   "Fuente": st.column_config.TextColumn(width="medium"), "Notas": st.column_config.TextColumn(width="medium")})

FIELD = {"Valor": "base", "Bajo": "low", "Alto": "high", "Estado": "status", "Fuente": "source", "Notas": "notes"}


def _same(a, b) -> bool:
    na = a is None or (isinstance(a, float) and pd.isna(a)) or a == ""
    nb = b is None or (isinstance(b, float) and pd.isna(b)) or b == ""
    if na or nb:
        return na and nb
    try:
        return abs(float(a) - float(b)) < 1e-12
    except (TypeError, ValueError):
        return str(a) == str(b)


c = st.columns([1, 1, 2])
if c[0].button("Aplicar cambios", type="primary"):
    new = dict(edits)
    for r in ed.to_dict("records"):
        p_ = raw.param(r["Id"])
        ch = {}
        for col, fld in FIELD.items():
            v = r[col]
            if not _same(v, getattr(p_, fld)):
                ch[fld] = (None if v is None or (isinstance(v, float) and pd.isna(v)) else float(v)) if fld in ("base", "low", "high") else (v or "")
        if ch:
            new[r["Id"]] = ch
        else:
            new.pop(r["Id"], None)
    lib.set_edits(new)
    st.rerun()
if c[1].button("Deshacer todos", disabled=not edits):
    lib.set_edits({})
    st.rerun()
if edits:
    esc = gestion.active()
    c[2].download_button(f"Descargar los {len(edits)} cambios en Excel", lib.edits_workbook(edits, meta={"escenario": esc["nombre"], "version": gestion.model_version()}),
                         file_name=f"cambios_datos_{esc['id']}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    lib.label(f"Cambios aplicados ({len(edits)})")
    lib.grid(pd.DataFrame([{"Variable": raw.param(k).name or k, "Id": k,
                            **{lbl: f"{getattr(raw.param(k), fld)} → {v[fld]}" for lbl, fld in FIELD.items() if fld in v}} for k, v in edits.items()]).fillna(""))
st.markdown('<div class="gls-note">Un dato vacío es un dato pendiente: el modelo no lo rellena nunca. Las decisiones de la red '
            "(opciones de B2) se editan en sus tablas de datos, no aquí.</div>", unsafe_allow_html=True)

tb = lib.tables()
req = pd.read_csv(tb.path / "data_requests.csv")
with st.expander(f"Datos pendientes de recibir — {len(req)}"):
    st.markdown("Lo que falta para completar los bloques, con su fuente prevista. Mientras no llegue, el resultado que depende de ello sale como «—».")
    lib.grid(req.rename(columns={"id": "Dato", "unit": "Unidad", "purpose": "Para qué", "needed_by": "Alternativas",
                                 "pending_source": "Fuente prevista", "priority": "Prioridad", "status": "Estado"})
             [["Dato", "Para qué", "Fuente prevista", "Prioridad"]], height=480)
