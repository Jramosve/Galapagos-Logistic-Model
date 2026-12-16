"""2 · Configurar escenario: los inputs del cliente, el gestor de escenarios y qué cambia frente al caso base."""
import lib
import gestion
import numpy as np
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
c = st.columns([3, 1, 1, 1], vertical_alignment="bottom")     # botones en la misma línea que el selector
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

# ---------------------------------------------------------------- inputs del cliente, por bloques del modelo
lib.step(2, "Supuestos del cliente", "Cada bloque resume un módulo del modelo técnico; el resto de parámetros son de ALG y se ven "
         "con su fuente en «Datos y fuentes».")
BLOCK_CSS = f"""<style>
.gls-blk {{display:flex; align-items:baseline; gap:8px; margin:0 0 2px 0;}}
.gls-blk b {{color:{lib.NAVY}; font-size:1.0rem; letter-spacing:.2px;}}
.gls-blk span {{font-size:.72rem; font-weight:600; color:{lib.BLUE}; background:{lib.PALE}; padding:1px 8px; border-radius:10px;}}
.gls-blk-t {{font-size:.8rem; color:#5A6B80; margin:0 0 8px 0; min-height:2.4em;}}
</style>"""


def block(title: str, module: str, text: str) -> None:
    st.markdown(BLOCK_CSS + f'<div class="gls-blk"><b>{title}</b><span>{module}</span></div><div class="gls-blk-t">{text}</div>',
                unsafe_allow_html=True)


sol = lib.solution()
scens = lib.scenarios()
alts_t = tb.alternatives.set_index("config_id")
ALT_LABEL = {str(r.alternativa): f"{r.alternativa} · {r.label.split(' · ')[0]}" for r in alts_t.itertuples()}   # alternatives.csv
VESSEL_LABEL = {v: tb.vessel(v)["label"] for v in dict.fromkeys(alts_t["buque"])}
cur_id = sol.get("preset") if sol.get("preset") in alts_t.index else "1-MP"
alt_ids, ves_ids = list(ALT_LABEL), list(VESSEL_LABEL)
tests = dict(sol.get("tests", {}))
H_BLK = 270          # misma altura en los bloques de cada fila (Javi cuida las alineaciones)

alt_pre = st.session_state.get("cli:alt", str(alts_t.loc[cur_id, "alternativa"]))
H1 = H_BLK + (85 if alt_pre == "6" else 0)
r1 = st.columns(2)
with r1[0].container(border=True, height=H1):
    block("Escenario de demanda", "B1 · Demanda", "Carga = población equivalente (residentes y turistas) × consumo por habitante.")
    sc_new = st.selectbox("Crecimiento turístico", scens, index=scens.index(sol.get("sc", "base")) if sol.get("sc", "base") in scens else 0,
                          format_func=lambda x: lib.SCENARIO_LABEL.get(x, x), key="cli:sc")
    s_d = lib.demand_summary(sc_new, 1000, tuple(sorted({"dem.visitors.stay_nights": 8.0, "dem.int.sigma_level": 0.084,
                                                          "dem.vis.noise_sd": 0.079}.items())))
    y_end = s_d["years"][-1]
    st.markdown(f'<div class="gls-note">Carga 2025: <b>{lib.fmt(float(np.percentile(s_d["total"][:, 0], 50)))} t</b> · '
                f'{y_end}: <b>{lib.fmt(float(np.percentile(s_d["total"][:, -1], 50)))} t</b> (escenario central).</div>',
                unsafe_allow_html=True)
reg0 = lib.load_scenario(sc_new).resolved_registry()
with r1[1].container(border=True, height=H1):
    block("Red logística", "B2 · Red", "Qué infraestructura se construye y cómo llega la carga a cada isla.")
    alt_sel = st.selectbox("Alternativa de inversión", alt_ids, index=alt_ids.index(str(alts_t.loc[cur_id, "alternativa"])),
                           format_func=ALT_LABEL.get, key="cli:alt")
    alt6 = {}
    if alt_sel == "6":       # alternativa 6: hub insular (Javi, 11/12/2026)
        hubs = [o for o in tb.options("ruta3") if o.startswith("feeder_desde_") and o != "feeder_desde_hub"]
        HUB_LABEL = {"feeder_desde_sc": "San Cristóbal (La Predial)", "feeder_desde_itabaca": "Santa Cruz (Itabaca)",
                     "feeder_desde_ayora": "Santa Cruz (feeder desde Puerto Ayora)"}
        cur_hub = sol.get("cfg", {}).get("ruta3") if str(alts_t.loc[cur_id, "alternativa"]) == "6" else None
        alt6["ruta3"] = st.selectbox("Hub del feeder a Isabela y Floreana", hubs, index=hubs.index(cur_hub) if cur_hub in hubs else 0,
                                     format_func=lambda o: HUB_LABEL.get(o, o), key="cli:hub6")
    desc = alts_t[alts_t["alternativa"].astype(str) == alt_sel]["description"].iloc[0]
    st.markdown(f'<div class="gls-note">{desc}</div>', unsafe_allow_html=True)

r2 = st.columns(2)
H2 = 340 + (80 if alt_sel == "6" else 0)
with r2[0].container(border=True, height=H2):
    block("Operación", "B3 · Operación", "Con qué buque y qué nivel de servicio se abastece a las islas.")
    ves_sel = st.selectbox("Tipo de buque", ves_ids, index=ves_ids.index(str(alts_t.loc[cur_id, "buque"])),
                           format_func=VESSEL_LABEL.get, key="cli:buque")
    alt_new = alts_t.index[(alts_t["alternativa"].astype(str) == alt_sel) & (alts_t["buque"] == ves_sel)][0]
    viable = alt_new in tb.menu_ids
    if not viable:
        from gls.network.engine import evaluate
        ev = evaluate(tb, tb.preset(alt_new))
        st.markdown(f'<div class="gls-note"><b>No es viable con esta alternativa.</b> {"; ".join(ev.violations[:2])}</div>',
                    unsafe_allow_html=True)
    co = st.columns(2)
    hw = co[0].number_input("Frecuencia mínima (días)", 3.0, 30.0,
                            float(tests.get("ops.contour.max_headway_days", reg0.get("ops.contour.max_headway_days"))), 0.5, format="%.1f", key="cli:hw",
                            help="Requisito de servicio: cada cuántos días, como máximo, llega un buque a cada isla (intervalo máximo entre escalas)")
    e2e_max = co[1].number_input("Plazo máximo de entrega (días)", 5.0, 60.0,
                                 float(tests.get("ops.contour.e2e_max_days", reg0.get("ops.contour.e2e_max_days"))), 1.0, format="%.0f", key="cli:e2e",
                                 help="Desde la entrega en PuertoGal hasta el patio de la isla")
    TRUCKS = {1.0: "Los que pida la descarga", 0.0: "Los de hoy"}
    tr0 = float(tests.get("ops.truck.auto", reg0.get("ops.truck.auto")))
    trucks_auto = st.radio("Camiones del muelle al centro de desconsolidación", list(TRUCKS), format_func=TRUCKS.get,
                           index=0 if tr0 == 1 else 1, horizontal=True, key="cli:trucks",
                           help="Con los de hoy, si no dan abasto, frenan la descarga aunque el muelle sea más rápido")
    if alt_sel == "6" and viable:
        nv0 = int(tests.get("ops.trunk.vessels", reg0.get("ops.trunk.vessels")))
        alt6["ops.trunk.vessels"] = st.radio("Buques del troncal", [1, 2], index=[1, 2].index(nv0) if nv0 in (1, 2) else 1,
                                             horizontal=True, key="cli:nv6",
                                             help="Con 1 buque y salida semanal hacen falta ≥14 kn sobre ~1.400 mn")
with r2[1].container(border=True, height=H2):
    block("Finanzas", "B4–B5 · Costes y financiero", "Quién invierte, opera y cobra, y bajo qué régimen de visitantes.")
    st.selectbox("Perímetro contractual", ["Sistema completo (hipótesis de partida)"], disabled=True, key="cli:per",
                 help="Se activará con el bloque financiero (B5), pendiente de cerrar con D&O y el MIT" if advanced else None)
    st.selectbox("Régimen de visitantes", ["Sin techo (régimen actual)"], disabled=True, key="cli:reg",
                 help="Los techos de visitantes se activarán cuando la DPNG fije un valor" if advanced else None)
if st.button("Aplicar supuestos", type="primary", disabled=not viable):
    tests.update({"ops.contour.max_headway_days": hw, "ops.contour.e2e_max_days": e2e_max, "ops.truck.auto": trucks_auto})
    cfg = tb.preset(alt_new) if alt_new != sol.get("preset") else sol["cfg"]
    if alt6:
        cfg = {**cfg, "ruta3": alt6["ruta3"]}
        tests["ops.trunk.vessels"] = float(alt6["ops.trunk.vessels"])
    st.session_state["solucion"] = {"preset": alt_new, "cfg": dict(cfg), "family": tb.preset_family(alt_new), "tests": tests,
                                    "changed": sol.get("changed", []) if alt_new == sol.get("preset") else [], "sc": sc_new,
                                    "name": tb.preset_label(alt_new)}
    st.session_state.pop("flota", None)       # la flota se vuelve a dimensionar con los nuevos supuestos
    st.rerun()
if advanced:
    st.markdown('<div class="gls-note">Para combinar decisiones a medida o fijar la flota con detalle, usa B2 y B3 en el modo técnico: lo que '
                "fijes allí queda en el escenario activo.</div>", unsafe_allow_html=True)

# ---------------------------------------------------------------- flota y servicio (según la alternativa aplicada)
lib.step(3, "Flota y servicio", "Cómo se sirve a cada isla con la alternativa aplicada y cuántos buques hacen falta. El modelo "
         "dimensiona la flota con la carga del año; aquí puedes cambiar la frecuencia de cada línea.")
sol = lib.solution()
yr = int(lib.sticky(st.columns([1, 3])[0].selectbox, "Año de diseño", "fl:year", options=[2025, 2030, 2035, 2045, 2055], index=3))
fl_cur = gestion.fleet_for(sol, yr)
sv = gestion.service(sol, fl_cur, yr)
by_role = {ln.role: ln for ln in sv["lines"]}
k_fl = gestion.key_results(sol, fl_cur, yr)
fam = str(sol.get("family", ""))
SERVICE_TXT = {
    "1": "Hoy: dos rutas separadas desde Guayaquil. Las rutas 1-2 llevan la carga de San Cristóbal y Santa Cruz; la Ruta 3, la de "
         "Floreana e Isabela, con su propio buque.",
    "2": "Una ruta troncal única de Guayaquil al hub de Baltra; desde allí un feeder rota por las islas y Santa Cruz se sirve por "
         "el canal de Itabaca.",
    "3": "Las mismas dos rutas de hoy, saliendo de la terminal nueva de PuertoGal.",
    "4": "Las dos rutas de hoy desde la terminal nueva de PuertoGal, con atraque directo en San Cristóbal y Santa Cruz.",
    "5": "Ruta troncal única desde la terminal nueva de PuertoGal al hub de Baltra; un feeder rota por las islas.",
    "6": "Troncal directo de PuertoGal a San Cristóbal y Santa Cruz; desde el hub insular un feeder lleva la carga precintada a "
         "Isabela y Floreana.",
}
st.markdown(f'<div class="gls-status">{SERVICE_TXT.get(fam, "")}</div>', unsafe_allow_html=True)
LINE_COLOR = {"principal": lib.LINE_COLOR["principal"], "ruta3": lib.LINE_COLOR["ruta3"], "feeder": lib.LINE_COLOR["feeder"]}
roles = [r for r in ("principal", "ruta3", "feeder") if r in by_role]
fleet_by = {l["role"]: l for l in k_fl["ops"]["lines"]}
cols = st.columns(len(roles)) if roles else []
every = {}
for c_, role in zip(cols, roles):
    ln = by_role[role]
    with c_.container(border=True):
        st.markdown(f'<div class="gls-blk"><b style="color:{LINE_COLOR[role]}">{gestion.line_label(role, sol["cfg"])}</b></div>'
                    f'<div class="gls-blk-t">{gestion.route_text(ln)}<br>Islas: '
                    f'{", ".join(lib.ISLAND_LABEL[i] for i in ln.islands)}</div>', unsafe_allow_html=True)
        h0 = float(fleet_by.get(role, {}).get("headway_days", ln.headway_days))
        h0 = h0 if h0 == h0 else 7.0
        every[role] = st.number_input("Frecuencia: un buque cada (días)", 2.0, 60.0, round(h0, 1), 0.5, format="%.1f", key=f"fl:x:{role}:{fam}",
                                      help="Días entre dos salidas seguidas de esta línea desde Guayaquil (o desde el hub)")
        nb = fleet_by.get(role, {}).get("fleet", float("nan"))
        st.markdown(f'<div class="gls-note">Ahora: <b>{lib.fmt(nb)}</b> buque(s), frecuencia de <b>{lib.fmt(365 / 12 / h0, 1)}</b> salidas al mes (una cada <b>{lib.fmt(h0, 1)}</b> días).</div>',
                    unsafe_allow_html=True)
if st.button("Recalcular la flota con estas frecuencias", type="primary"):
    o = st.session_state
    flota, rows = gestion.auto_fleet(sol, yr, int(o.get("fl:q", 50)), o.get(f"fl:buques:{fam}", "actuales" if fam == "1" else "nuevos"),
                                     "escalas", every, every.get("ruta3", 14.0), float(o.get("fl:v", 9.12)))
    o["flota"] = flota
    o["fl:rows"] = rows
    st.rerun()
with st.expander("Detalle de la flota y opciones (buques de hoy o nuevos, demanda de diseño)"):
    c = st.columns(3)
    buques = c[0].radio("Buques", ["actuales", "nuevos"], index=0 if fam == "1" else 1, horizontal=True, key=f"fl:buques:{fam}",
                        format_func={"actuales": "Los de hoy", "nuevos": "Nuevos (el modelo calcula el tamaño)"}.get)
    qq = int(c[1].selectbox("Demanda de diseño", [50, 75, 90], index=0, format_func=lambda v: f"P{v}", key="fl:q"))
    v_new = c[2].number_input("Velocidad de los buques nuevos a medida (nudos)", 4.0, 25.0, 9.12, 0.25, key="fl:v",
                              help="Solo para buques sin candidato en el catálogo. Por defecto, la del Fusión hoy (9,12 nudos)")
    fl = st.session_state.get("flota")
    rows = st.session_state.get("fl:rows") if fl and fl.get("key") == tuple(sorted(sol["cfg"].items())) else gestion.default_fleet(sol, yr)[1]
    if rows:
        df_r = pd.DataFrame(rows)
        if not advanced:
            df_r = df_r.drop(columns=["Nota"], errors="ignore")
        lib.grid(lib.table(df_r, {"Frecuencia (días)": 1, "Carga por escala (t)": 0, "Capacidad necesaria (t)": 0, "Rotación (d)": 1,
                                  "Buques": 0, "Espera por viaje (d)": 1}))
        st.markdown('<div class="gls-note">Capacidad necesaria = carga por escala × margen de punta ÷ ocupación máxima. Esta flota es la '
                    "del escenario activo: el Resumen y la comparación la usan. Guárdala con el escenario (paso 1).</div>",
                    unsafe_allow_html=True)
    elif fam == "1":
        st.markdown('<div class="gls-note">La operativa actual usa los buques y el calendario de hoy.</div>', unsafe_allow_html=True)

# ---------------------------------------------------------------- explicación frente al caso base
lib.step(4, "Qué cambia frente al caso base de ALG y por qué")
year = int(lib.sticky(st.selectbox, "Año", "cli:year", options=[2025, 2030, 2035, 2045, 2055], index=3))
base_sol = {"preset": "1-MP", "cfg": tb.preset("1-MP"), "family": tb.preset_family("1-MP"), "tests": {}, "sc": "base", "name": gestion.BASE_NAME}
cur = lib.solution()
k_cur = gestion.key_results(cur, gestion.fleet_for(cur, year), year)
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
