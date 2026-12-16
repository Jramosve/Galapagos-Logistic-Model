"""Cadena logística ilustrativa de un viaje tipo (página «Resumen»).

Para la solución activa y su flota, dibuja en días cómo avanza la carga: recepción en Guayaquil (en la terminal nueva, los
días de cada tipo de carga de la regla de recepción `ops.recv.*`: pesada, media y refrigerada justo antes del zarpe; en
la operación actual, la pesada y la general durante el intervalo y la refrigerada el día previo al zarpe),
carga del buque, navegación, descarga en cada escala, feeder desde el hub si lo hay y transbordo o camión hasta el
centro de desconsolidación de cada isla. Todo sale de las líneas de B3 (`gls.operations.patterns.build_lines`) con el
registro y la flota de la solución; las duraciones de los tramos en tierra son las del simulador (`lib.journey_timeline`).

Es un viaje tipo sin colas ni meteorología: los días medios hasta el patio de la simulación (con la espera de la carga
hasta el zarpe y las colas) están en las tarjetas del Resumen.
"""
from __future__ import annotations

import math

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import lib
from gls.operations.patterns import FEEDER_DERAT_ID, HUB_ABG_ID
from gls.operations.reception import load_rule, uses_rule

GROUP_LABEL = {"pesada": "carga pesada", "media": "carga media y general", "reefer": "carga refrigerada"}
LAND_DAYS = {"gabarra": 0.15, "cruce_canal": 0.15, "terrestre": 0.2}      # como `lib.journey_timeline` (STEP)
LAND_LABEL = {"gabarra": "Transbordo en gabarra", "cruce_canal": "Cruce del canal de Itabaca", "terrestre": "Camión al centro de desconsolidación"}
STAGE_COLOR = {"recepcion": lib.NAVY, "reefer": lib.TEAL, "carga": lib.BLUE, "navegacion": "#9CC3E6", "descarga": lib.AMBER,
               "hub": "#7FC8C1", "tierra": lib.GREY}
STAGE_LEGEND = {"recepcion": "Recepción en Guayaquil", "reefer": "Carga refrigerada", "carga": "Carga del buque",
                "navegacion": "Navegación", "descarga": "Descarga", "hub": "Hub (cross-dock)", "tierra": "Transbordo y camión"}


def _num(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def _land_legs(plan, isl: str) -> list[tuple[str, str, str]]:
    """Tramos no marítimos (desde, hasta, modo) de la ruta de una isla tras su última escala."""
    tb = lib.tables()
    keys = [k for k in plan.routes if not k.startswith("retorno") and k.split("|")[0] == isl]
    key = next((k for k in keys if "|" not in k or k.endswith("|multiescala")), keys[0] if keys else None)
    if key is None:
        return []
    out = []
    for lid in plan.routes[key]:
        f, t, m = tb.ends(lid, plan.origin, getattr(plan, "origin_r3", None))
        if m in LAND_DAYS:
            out.append((f, t, m))
    return out


def build(plan, lines, reg, dem_y: dict, heavy_share: float, cfg: dict, label_fn) -> list[dict]:
    """Una lista de paneles (uno por línea) con sus tramos (fila, inicio, fin, tipo, texto) y los hitos de llegada
    al centro de desconsolidación de cada isla."""
    g = lambda pid: _num(reg.get(pid)) if pid in reg and reg.param(pid).base is not None else float("nan")
    by_role = {ln.role: ln for ln in lines}
    panels = []
    hub_ready = {}      # isla → día en que su carga queda en el hub (para el feeder)
    for role in [r for r in ("principal", "ruta3", "feeder") if r in by_role]:
        ln = by_role[role]
        pat = ln.patterns[0]
        H = _num(ln.headway_days)
        speed = _num(ln.speed_kn)
        if not (H == H and speed == speed and speed > 0):
            continue
        rows = []
        sections = [(0, "Hub" if role == "feeder" else "Guayaquil")]    # tramos de la cadena (Javi 15/12/2026)
        call = {i: dem_y.get(i, 0.0) * H / 365 for i in pat.islands}
        tons = sum(call.values())
        if role == "feeder":
            t0 = max([hub_ready.get(i, 0.0) for i in pat.islands] or [0.0])
            lp = _num(ln.load_t_per_day)
            island_hub = str(cfg.get("ruta3", "")).startswith("feeder_desde_") and cfg.get("ruta3") != "feeder_desde_hub"
            extra = (g(HUB_ABG_ID) + g(FEEDER_DERAT_ID)) if island_hub else 0.0
            L = (tons / lp if lp == lp and lp > 0 else 0.0) + (extra if extra == extra else 0.0)
            rows.append(("Cross-dock y carga del feeder en el hub" + (" (verificación ABG)" if island_hub else ""),
                         t0, t0 + L, "hub", f"{lib.fmt(L, 1)} d"))
            t = t0 + L
        else:
            lp = _num(ln.load_t_per_day)
            L = tons / lp if lp == lp and lp > 0 else _num(ln.load_days)
            rule = load_rule(reg)
            if uses_rule(ln.origin) and rule.ok:    # terminal nueva: días de recepción por tipo de carga (Javi, 16/12/2026)
                dep = rule.window_days
                for gr in rule.groups:
                    a, b = gr.first_day - 1, gr.last_day
                    rows.append((f"Recepción en PuertoGal: {GROUP_LABEL.get(gr.name, gr.label)}", a, b,
                                 "reefer" if gr.name == "reefer" else "recepcion", f"espera {lib.fmt(rule.wait_days(gr), 1)} d"))
            else:
                dep = H
                heavy_end = max(0.0, (H - 1) * heavy_share) if heavy_share == heavy_share else 0.0
                rows.append(("Recepción en PuertoGal: carga pesada", 0.0, heavy_end, "recepcion", f"{lib.fmt(heavy_end, 1)} d"))
                rows.append(("Recepción en PuertoGal: carga general", heavy_end, H - 1, "recepcion", f"{lib.fmt(H - 1 - heavy_end, 1)} d"))
                rows.append(("Llega la carga refrigerada", H - 1, H, "reefer", "el día previo al zarpe"))
            L = min(L, dep) if L == L else 0.0
            rows.append((f"Carga del buque en {lib.NODE_SHORT.get(ln.origin, lib.node_name(ln.origin))}", dep - L, dep, "carga",
                         f"{lib.fmt(L, 1)} d · zarpa el día {lib.fmt(dep, 0)}"))
            t = dep
        milestones = []
        for s in pat.stops:
            sail = _num(s.nm_from_prev) / speed / 24
            name = lib.NODE_SHORT.get(s.node, lib.node_name(s.node))
            sec = (lib.ISLAND_LABEL[s.islands[0]] if len(s.islands) == 1 else name) if s.islands else name
            sections.append((len(rows), sec))
            if sail == sail:
                rows.append((f"Navegación a {name}", t, t + sail, "navegacion", f"{lib.fmt(sail, 1)} d"))
                t += sail
            here = sum(call.get(i, 0.0) for i in s.islands)
            prod = _num(s.prod_t_per_day)
            dis = max(_num(s.min_stay_days) or 0.0, here / prod) if prod == prod and prod > 0 else 0.0
            dis_row = f"Descarga en {name}"
            rows.append((dis_row, t, t + dis, "descarga", f"{lib.fmt(here)} t · {lib.fmt(dis, 1)} d"))
            for i in s.islands:
                ta = t + dis / 2                       # la carga de la isla, a mitad de la descarga
                if role != "feeder" and "feeder" in by_role and i in by_role["feeder"].patterns[0].islands:
                    hub_ready[i] = ta
                    continue
                tt, last_row = ta, dis_row
                for f, to, m in _land_legs(plan, i):
                    d = LAND_DAYS[m]
                    lab = LAND_LABEL[m] if not (m == "terrestre" and to not in ("sc_desconsolidacion", "puerto_ayora")) else "Camión al patio"
                    last_row = f"{lab} · {lib.ISLAND_LABEL[i]}"
                    rows.append((last_row, tt, tt + d, "tierra", ""))
                    tt += d
                milestones.append((i, tt, last_row))
            t += dis + (_num(s.dwell_days) or 0.0)
        sail_back = _num(pat.nm_return) / speed / 24
        rot = t + (sail_back if sail_back == sail_back else 0.0)
        panels.append({"role": role, "title": label_fn(role, cfg), "rows": rows, "milestones": milestones, "sections": sections, "H": H,
                       "rotation": rot, "fleet": _num(ln.fleet), "tons": tons, "origin": ln.origin})
    return panels


def figure(panels: list[dict]) -> go.Figure:
    """Un diagrama de Gantt por línea, con el mismo eje de días para todas (ejes alineados)."""
    n = len(panels)
    heights = [max(len(p["rows"]), 3) for p in panels]
    height = 110 + 26 * sum(heights) + 70 * n
    fig = make_subplots(rows=n, cols=1, shared_xaxes=True, vertical_spacing=(95 / height) if n > 1 else 0.02,
                        row_heights=heights, subplot_titles=[
                            f"{p['title']} · frecuencia: un buque cada {lib.fmt(p['H'], 1)} días · {lib.fmt(p['tons'])} t por viaje" for p in panels])
    x_max = max([max([r[2] for r in p["rows"]] + [m[1] for m in p["milestones"]]) for p in panels] + [1.0])
    shown = set()
    for k, p in enumerate(panels, start=1):
        ys = [r[0] for r in p["rows"]]
        for lab, a, b, kind, txt in p["rows"]:
            fig.add_trace(go.Bar(y=[lab], x=[max(b - a, 0.04)], base=[a], orientation="h", marker_color=STAGE_COLOR[kind],
                                 marker_line_width=0, name=STAGE_LEGEND[kind], legendgroup=kind, showlegend=kind not in shown,
                                 text=[txt], textposition="outside" if b - a < x_max * 0.12 else "inside",
                                 insidetextanchor="middle", textfont=dict(size=11),
                                 hovertemplate=f"<b>{lab}</b><br>día {lib.fmt(a, 1)} → día {lib.fmt(b, 1)}<extra></extra>"),
                          row=k, col=1)
            shown.add(kind)
        for isl, t, row_lab in p["milestones"]:
            fig.add_trace(go.Scatter(x=[t], y=[row_lab], mode="markers+text", marker=dict(symbol="diamond", size=13, color=lib.GREEN,
                                                                                        line=dict(color="white", width=1)),
                                     text=[f"  {lib.ISLAND_LABEL[isl]}: día {lib.fmt(t, 1)}"], textposition="middle right",
                                     textfont=dict(size=11, color=lib.GREEN), name="Carga en el centro de desconsolidación",
                                     legendgroup="hito", showlegend="hito" not in shown, cliponaxis=False,
                                     hovertemplate=f"<b>{lib.ISLAND_LABEL[isl]}</b>: carga en destino el día {lib.fmt(t, 1)}<extra></extra>"),
                          row=k, col=1)
            shown.add("hito")
        nr = len(ys)
        for idx, (i0, name) in enumerate(p.get("sections", [])):
            if i0 >= nr:
                continue
            if i0 > 0:                       # línea de puntos sutil entre tramos
                fig.add_hline(y=nr - i0 - 0.5, line=dict(color="#B8C4D2", width=1, dash="dot"), row=k, col=1)
            fig.add_annotation(xref=f"x{k} domain" if k > 1 else "x domain", yref=f"y{k}" if k > 1 else "y", x=1, y=nr - 1 - i0,
                               text=name, showarrow=False, xanchor="right", font=dict(size=10, color="#8A9BB0"))
        fig.update_yaxes(categoryorder="array", categoryarray=ys[::-1], row=k, col=1, tickfont=dict(size=11))
    fig.update_xaxes(range=[0, math.ceil(x_max * 1.22) + 0.5], dtick=1 if x_max < 20 else 2, gridcolor="#EEF2F6", zeroline=False,
                     showticklabels=True, ticks="outside", ticklen=3, tickcolor="#C9D3DE")
    fig.update_xaxes(title_text="días desde que empieza la recepción de la carga en Guayaquil", row=n, col=1)
    fig.update_layout(uniformtext_minsize=10, uniformtext_mode="show", barmode="overlay", bargap=0.35, height=height, margin=dict(l=10, r=10, t=40, b=40),
                      legend=dict(orientation="h", y=-0.12 if n > 1 else -0.25, x=0.5, xanchor="center", font=dict(size=11)),
                      plot_bgcolor="white", paper_bgcolor="white", font=dict(family=lib.FONT, color="#26364A"))
    for a in fig.layout.annotations:
        a.update(x=0, xanchor="left", font=dict(size=13, color=lib.NAVY))
    return fig


def heavy_share(cat_share: dict[str, float]) -> float:
    """Parte de la recepción que va primero: las categorías de la primera etapa de la lámina ALG
    (`secuencia_carga.csv`, carga pesada y construcción) sobre la demanda del año por categoría."""
    seq = lib.loading_sequence()
    first = str(seq.sort_values("order").iloc[0]["categories"]).split(";")
    tot = sum(v for v in cat_share.values() if v == v)
    return sum(cat_share.get(c, 0.0) for c in first) / tot if tot else float("nan")


# ------------------------------------------------------------------ camiones del muelle al centro de desconsolidación
ROAD = {"santa_cruz": "itabaca_puerto_ayora", "san_cristobal": "sc_muelle_desconsolidacion"}
WORK_NODE = {"santa_cruz": "itabaca_fondeo", "san_cristobal": "sc_fondeo"}      # horas de trabajo de la descarga hoy


def trucks(lines, reg) -> list[dict]:
    """Camiones que hacen falta en San Cristóbal y Santa Cruz para que la descarga no espere a ningún camión (Javi 15/12/2026).

    Cada camión hace un ciclo = enganche en el muelle + ida + cambio de plataforma en el centro + vuelta. En el muelle sale
    una unidad cada `max(enganche, minutos entre unidades descargadas)`; con ese ritmo, los camiones necesarios son
    ciclo ÷ minutos entre unidades, redondeado hacia arriba. Ritmo de descarga = productividad de la escala (t/día) ÷ t por
    unidad, repartida en las horas de trabajo de la descarga en la isla (las de la operación actual, del registro).
    El viaje Itabaca–Puerto Ayora es el del registro; el de San Cristóbal sale de su distancia con la misma velocidad media."""
    g = lambda pid: _num(reg.get(pid)) if pid in reg and reg.param(pid).base is not None else float("nan")
    hook, drop, t_unit = g("ops.truck.hook_minutes"), g("ops.truck.drop_minutes"), g("net.unit.t_per_container")
    v_kmmin = g("ops.road.itabaca_puerto_ayora.km") / g("ops.road.itabaca_puerto_ayora.trip_minutes")
    out = []
    for isl in ("san_cristobal", "santa_cruz"):
        stop = next((s for ln in lines if ln.role != "ruta3" for s in ln.patterns[0].stops if isl in s.islands), None)
        if stop is None:
            continue
        trip = g(f"ops.road.{ROAD[isl]}.trip_minutes")
        if trip != trip:
            trip = g(f"ops.road.{ROAD[isl]}.km") / v_kmmin
        wh = g(f"ops.work_hours.{stop.node}.hours_per_day")
        wh = wh if wh == wh else g(f"ops.work_hours.{WORK_NODE[isl]}.hours_per_day")
        units_h = _num(stop.prod_t_per_day) / t_unit / wh
        every = max(hook, 60 / units_h) if units_h == units_h and units_h > 0 else float("nan")
        cycle = hook + trip + drop + trip
        n = math.ceil(cycle / every - 1e-9) if every == every and cycle == cycle else float("nan")
        out.append({"Isla": lib.ISLAND_LABEL[isl], "Descarga (unidades/h)": units_h, "Una unidad cada (min)": every,
                    "Viaje ida (min)": trip, "Ciclo del camión (min)": cycle, "Camiones necesarios": n,
                    "Hoy": g(f"ops.truck.{isl}.count")})
    return out
