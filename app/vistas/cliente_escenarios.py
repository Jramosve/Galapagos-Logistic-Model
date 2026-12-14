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
alts_t = tb.alternatives.set_index("config_id")
ALT_LABEL = {str(r.alternativa): f"{r.alternativa} · {r.label.split(' · ')[0]}" for r in alts_t.itertuples()}   # alternatives.csv
VESSEL_LABEL = {v: tb.vessel(v)["label"] for v in dict.fromkeys(alts_t["buque"])}
cur_id = sol.get("preset") if sol.get("preset") in alts_t.index else "1-MP"
alt_ids, ves_ids = list(ALT_LABEL), list(VESSEL_LABEL)
alt_sel = c[1].selectbox("Alternativa de inversión", alt_ids, index=alt_ids.index(str(alts_t.loc[cur_id, "alternativa"])),
                         format_func=ALT_LABEL.get, key="cli:alt")
reg0 = lib.load_scenario(sc_new).resolved_registry()
tests = dict(sol.get("tests", {}))
hw = c[2].number_input("Intervalo máximo entre escalas (días)", 3.0, 30.0, float(tests.get("ops.contour.max_headway_days", reg0.get("ops.contour.max_headway_days"))),
                       0.5, key="cli:hw", help="Requisito de servicio del cliente")
c = st.columns(3)
ves_sel = c[0].selectbox("Tipo de buque", ves_ids, index=ves_ids.index(str(alts_t.loc[cur_id, "buque"])),
                         format_func=VESSEL_LABEL.get, key="cli:buque")
alt_new = alts_t.index[(alts_t["alternativa"].astype(str) == alt_sel) & (alts_t["buque"] == ves_sel)][0]
viable = alt_new in tb.menu_ids
if not viable:
    from gls.network.engine import evaluate
    ev = evaluate(tb, tb.preset(alt_new))
    c[1].markdown(f'<div class="gls-note"><b>No es viable.</b> {"; ".join(ev.violations[:2])}</div>', unsafe_allow_html=True)
alt6 = {}
if alt_sel == "6" and viable:      # alternativa 6: hub insular y nº de buques del troncal (Javi, 11/12/2026)
    hubs = [o for o in tb.options("ruta3") if o.startswith("feeder_desde_") and o != "feeder_desde_hub"]
    HUB_LABEL = {"feeder_desde_sc": "San Cristóbal (La Predial)", "feeder_desde_itabaca": "Santa Cruz (Itabaca)",
                 "feeder_desde_ayora": "Santa Cruz (feeder desde Puerto Ayora)"}
    c6 = st.columns(3)
    cur_hub = sol.get("cfg", {}).get("ruta3") if sol.get("preset") == alt_new else None
    alt6["ruta3"] = c6[0].selectbox("Hub del feeder", hubs, index=hubs.index(cur_hub) if cur_hub in hubs else 0,
                                    format_func=lambda o: HUB_LABEL.get(o, o), key="cli:hub6")
    nv0 = int(tests.get("ops.trunk.vessels", reg0.get("ops.trunk.vessels")))
    alt6["ops.trunk.vessels"] = c6[1].radio("Buques del troncal", [1, 2], index=[1, 2].index(nv0) if nv0 in (1, 2) else 1,
                                            horizontal=True, key="cli:nv6",
                                            help="Con 1 buque y salida semanal hacen falta ≥14 kn sobre ~1.400 mn")
c2 = st.columns(3)
e2e_max = c[2].number_input("Plazo máximo de entrega (días)", 5.0, 60.0, float(tests.get("ops.contour.e2e_max_days", reg0.get("ops.contour.e2e_max_days"))),
                            1.0, key="cli:e2e", help="Desde la entrega en PuertoGal hasta el patio de la isla")
c2[0].selectbox("Perímetro contractual", ["Sistema completo (hipótesis de partida)"], disabled=True, key="cli:per",
               help="Se activará con el bloque financiero (B5), pendiente de cerrar con D&O y el MIT" if advanced else None)
c2[1].selectbox("Régimen de visitantes", ["Sin techo (régimen actual)"], disabled=True, key="cli:reg",
               help="Los techos de visitantes se activarán cuando la DPNG fije un valor")
if st.button("Aplicar supuestos", type="primary", disabled=not viable):
    tests.update({"ops.contour.max_headway_days": hw, "ops.contour.e2e_max_days": e2e_max})
    cfg = tb.preset(alt_new) if alt_new != sol.get("preset") else sol["cfg"]
    if alt6:
        cfg = {**cfg, "ruta3": alt6["ruta3"]}
        tests["ops.trunk.vessels"] = float(alt6["ops.trunk.vessels"])
    st.session_state["solucion"] = {"preset": alt_new, "cfg": dict(cfg), "family": tb.preset_family(alt_new), "tests": tests,
                                    "changed": sol.get("changed", []) if alt_new == sol.get("preset") else [], "sc": sc_new,
                                    "name": tb.preset_label(alt_new)}
    st.rerun()
if advanced:
    st.markdown('<div class="gls-note">Para combinar decisiones a medida o fijar la flota con detalle, usa B2 y B3 en el modo técnico: lo que '
                "fijes allí queda en el escenario activo.</div>", unsafe_allow_html=True)

# ---------------------------------------------------------------- flota y servicio
lib.step(3, "Flota y servicio", "El modelo calcula el tamaño de buque y cuántos hacen falta con la carga proyectada.")
sol = lib.solution()
c = st.columns(2)
buques = c[0].radio("Buques", ["actuales", "nuevos"], horizontal=True, key="fl:buques",
                    format_func={"actuales": "Los mismos buques de hoy", "nuevos": "Buques nuevos (el modelo calcula el tamaño)"}.get)
criterio = c[1].radio("Criterio", ["escalas", "servicio"], horizontal=True, key="fl:criterio",
                      format_func={"escalas": "Fijo cada cuántos días sale el buque", "servicio": "Servicio mínimo (intervalo máximo)"}.get)
c = st.columns(4)
yr = int(c[0].selectbox("Año de diseño", [2025, 2030, 2035, 2045, 2055], index=3, key="fl:year"))
qq = int(c[1].selectbox("Demanda de diseño", [50, 75, 90], index=0, format_func=lambda v: f"P{v}", key="fl:q"))
x_days = c[2].number_input("Rutas 1-2 y feeder: sale cada (días)", 2.0, 60.0, 7.0, 1.0, key="fl:x", disabled=criterio != "escalas",
                           help="El buque lleva la carga acumulada en esos días")
x_r3 = c[3].number_input("Ruta 3: sale cada (días)", 2.0, 60.0, 14.0, 1.0, key="fl:x3", disabled=criterio != "escalas")
v_new = st.number_input("Velocidad de los buques nuevos sin candidato en el catálogo (nudos)", 4.0, 25.0, 9.12, 0.25, key="fl:v",
                        disabled=buques != "nuevos", help="Solo para buques a medida. Por defecto, la del Fusión hoy (9,12 nudos)")
if st.button("Calcular la flota", type="primary"):
    flota, rows = gestion.auto_fleet(sol, yr, qq, buques, criterio, x_days, x_r3, v_new)
    st.session_state["flota"] = flota
    st.session_state["fl:rows"] = rows
fl = st.session_state.get("flota")
if fl and fl.get("key") == tuple(sorted(sol["cfg"].items())) and st.session_state.get("fl:rows"):
    lib.grid(lib.table(pd.DataFrame(st.session_state["fl:rows"]), {"Sale cada (d)": 1, "Carga por escala (t)": 0, "Capacidad necesaria (t)": 0,
                                                                   "Rotación (d)": 1, "Buques": 0, "Espera por viaje (d)": 1}))
    st.markdown('<div class="gls-note">Capacidad necesaria = carga por escala × margen de punta ÷ ocupación máxima. Esta flota es la del '
                "escenario activo: el Resumen, la comparación y el simulador ya la usan. Guárdala con el escenario (paso 1).</div>",
                unsafe_allow_html=True)
elif fl:
    st.markdown('<div class="gls-note">Hay una flota definida en B3 (modo avanzado) para esta solución.</div>', unsafe_allow_html=True)

# ---------------------------------------------------------------- explicación frente al caso base
lib.step(4, "Qué cambia frente al caso base de ALG y por qué")
year = int(lib.sticky(st.selectbox, "Año", "cli:year", options=[2025, 2030, 2035, 2045, 2055], index=3))
base_sol = {"preset": "1-MP", "cfg": tb.preset("1-MP"), "family": tb.preset_family("1-MP"), "tests": {}, "sc": "base", "name": gestion.BASE_NAME}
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
    if advanced:
        st.markdown('<div class="gls-note">Cuando estén los costes (B4), aquí aparecerán también inversión, coste por tonelada y TIR.</div>',
                unsafe_allow_html=True)
