"""2 · Configurar escenario: los inputs del cliente, el gestor de escenarios y qué cambia frente al caso base."""
import lib
import gestion
import pandas as pd
import streamlit as st

lib.header("Configurar escenario", "Elige los supuestos del cliente, guarda el escenario y mira qué cambia frente al caso base de ALG")
gestion.banner()
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")
advanced = st.session_state.get("modo") == "Avanzado"

# ---------------------------------------------------------------- gestor de escenarios
lib.step(1, "Escenarios guardados")
scs = gestion.list_scenarios()
names = {s["id"]: s["nombre"] + (" · protegido" if s.get("bloqueado") else "") for s in scs}
c = st.columns([3, 1, 1, 1])
pick = c[0].selectbox("Escenario", list(names), index=list(names).index(gestion.active()["id"]) if gestion.active()["id"] in names else 0,
                      format_func=names.get, key="esc:pick")
if c[1].button("Cargar", width="stretch"):
    gestion.apply(gestion.get(pick))
    st.rerun()
sel = gestion.get(pick)
if c[2].button("Duplicar", width="stretch"):
    dup = dict(sel, id=gestion._slug(sel["nombre"] + " copia"), nombre=sel["nombre"] + " (copia)", bloqueado=False, integrado=False,
               basado_en=sel["nombre"])
    ok, msg = gestion.save(dup)
    st.toast(msg)
if c[3].button("Borrar", width="stretch", disabled=bool(sel.get("bloqueado"))):
    ok, msg = gestion.delete(pick)
    st.toast(msg)
    st.rerun()
st.markdown(f'<div class="gls-note">{sel.get("descripcion") or "Sin descripción."} '
            + (f'Guardado el {sel["actualizado"]} con el modelo {sel.get("version_modelo", "")}.' if sel.get("actualizado") else "")
            + "</div>", unsafe_allow_html=True)
with st.expander("Guardar el estado actual como escenario · renombrar"):
    c = st.columns([2, 3, 1])
    nm = c[0].text_input("Nombre", key="esc:name")
    ds = c[1].text_input("Descripción", key="esc:desc")
    if c[2].button("Guardar", width="stretch"):
        if not nm.strip():
            st.toast("Pon un nombre al escenario.")
        else:
            ok, msg = gestion.save(gestion.snapshot(nm.strip(), ds, based_on=gestion.active()["nombre"]),
                                   overwrite=st.session_state.get("esc:over", False))
            if ok:
                st.session_state["escenario_activo"] = gestion._slug(nm.strip())
            st.toast(msg)
    st.checkbox("Sobrescribir si ya existe (no aplica a escenarios protegidos)", key="esc:over")
    c = st.columns([3, 1])
    nn = c[0].text_input(f"Nuevo nombre para «{sel['nombre']}»", key="esc:rename")
    if c[1].button("Renombrar", width="stretch", disabled=bool(sel.get("bloqueado"))):
        st.toast(gestion.rename(pick, nn.strip())[1] if nn.strip() else "Pon el nuevo nombre.")
    if advanced and not sel.get("integrado"):
        if st.button("Desproteger" if sel.get("bloqueado") else "Proteger (escenario aprobado por ALG)"):
            st.toast(gestion.set_locked(pick, not sel.get("bloqueado"))[1])
            st.rerun()

# ---------------------------------------------------------------- inputs del cliente
lib.step(2, "Supuestos del cliente", "Los demás parámetros son de ALG: se ven con su fuente en «Datos y fuentes», pero no se editan aquí.")
sol = lib.solution()
c = st.columns(3)
scens = lib.scenarios()
sc_new = c[0].selectbox("Crecimiento turístico", scens, index=scens.index(sol.get("sc", "base")) if sol.get("sc", "base") in scens else 0,
                        format_func=lambda x: lib.SCENARIO_LABEL.get(x, x), key="cli:sc")
alt_new = c[1].selectbox("Alternativa logística", tb.preset_ids, index=tb.preset_ids.index(sol.get("preset", "A")),
                         format_func=lambda x: f"{x} · {alts.loc[x, 'label']}", key="cli:alt")
reg0 = lib.load_scenario(sc_new).resolved_registry()
tests = dict(sol.get("tests", {}))
hw = c[2].number_input("Intervalo máximo entre escalas (días)", 3.0, 30.0, float(tests.get("ops.contour.max_headway_days", reg0.get("ops.contour.max_headway_days"))),
                       0.5, key="cli:hw", help="Requisito de servicio del cliente")
c = st.columns(3)
e2e_max = c[0].number_input("Plazo máximo de entrega (días)", 5.0, 60.0, float(tests.get("ops.contour.e2e_max_days", reg0.get("ops.contour.e2e_max_days"))),
                            1.0, key="cli:e2e", help="Desde la entrega en PuertoGal hasta el patio de la isla")
c[1].selectbox("Perímetro contractual", ["Sistema completo (hipótesis de partida)"], disabled=True, key="cli:per",
               help="Se activará con el bloque financiero (B5), pendiente de cerrar con D&O y el MIT")
c[2].selectbox("Régimen de visitantes", ["Sin techo (régimen actual)"], disabled=True, key="cli:reg",
               help="Los techos de visitantes se activarán cuando la DPNG fije un valor")
if st.button("Aplicar supuestos", type="primary"):
    cfg = tb.preset(alt_new) if alt_new != sol.get("preset") else sol["cfg"]
    tests.update({"ops.contour.max_headway_days": hw, "ops.contour.e2e_max_days": e2e_max})
    st.session_state["solucion"] = {"preset": alt_new, "cfg": dict(cfg), "family": tb.preset_family(alt_new), "tests": tests,
                                    "changed": sol.get("changed", []) if alt_new == sol.get("preset") else [], "sc": sc_new,
                                    "name": f"Alternativa {alt_new} · {alts.loc[alt_new, 'label']}"}
    st.rerun()
if advanced:
    st.markdown('<div class="gls-note">Para combinar decisiones a medida o fijar la flota, usa B2 y B3 en el modo técnico: lo que '
                "fijes allí queda en el escenario activo.</div>", unsafe_allow_html=True)

# ---------------------------------------------------------------- explicación frente al caso base
lib.step(3, "Qué cambia frente al caso base de ALG y por qué")
year = int(lib.sticky(st.selectbox, "Año", "cli:year", options=[2025, 2030, 2035, 2045, 2055], index=3))
base_sol = {"preset": "A", "cfg": tb.preset("A"), "family": tb.preset_family("A"), "tests": {}, "sc": "base", "name": gestion.BASE_NAME}
cur = lib.solution()
k_cur = gestion.key_results(cur, st.session_state.get("flota"), year)
k_base = gestion.key_results(base_sol, None, year)
changes, metrics = gestion.explain(cur, base_sol, k_cur, k_base)
if not changes:
    st.markdown('<div class="gls-note">Este escenario no cambia ningún supuesto del caso base.</div>', unsafe_allow_html=True)
for ch in changes:
    chips = " ".join(f'<span class="gls-pill" style="color:{lib.NAVY};background:#EAF3FB">{b}</span>' for b in ch["bloques"])
    st.markdown(lib.TABLE_CSS + f'<div style="border-top:1px solid #EEF2F6;padding:8px 0"><b>{ch["input"]}</b>: {ch["base"]} → '
                f'<b>{ch["ahora"]}</b><br><span style="font-size:.88rem;color:#26364A">{ch["por qué"]}</span><br>{chips}</div>',
                unsafe_allow_html=True)
if metrics:
    lib.label(f"Cifras clave · {year}")
    lib.grid(pd.DataFrame(metrics).drop(columns=["_d", "_better"]))
    st.markdown('<div class="gls-note">Cuando estén los costes (B4), aquí aparecerán también inversión, coste por tonelada y TIR.</div>',
                unsafe_allow_html=True)
