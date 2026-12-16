"""Entregables de B2: mapas de red (D1, Mermaid), registro y datos pendientes (D2),
matriz de alternativas (D3), matriz de compatibilidad (D4) y resultados por configuración.

Uso: python -m gls.network [--explorar] [--escenario base]
"""
from __future__ import annotations

import itertools
import math
from datetime import date

import pandas as pd

from gls.config.network_tables import MODE_VESSEL_ROLE, ORIGIN_TOKEN, NetworkTables, matches, parse_when
from gls.config.registry import Registry

from .engine import SEVERITY, evaluate, explore

# Unidad y fuente pendiente según el tipo de parámetro (vocabulario para la lista de peticiones).
REQUEST_KINDS = [
    # (fragmento del id, unidad, fuente pendiente, prioridad)
    (".payload_t", "t/call", "ALG / armadores: fichas técnicas (TPM, TEU, m de carril) y ocupación media", "alta"),
    (".speed_kn", "knots", "ALG / armadores: velocidad de servicio", "alta"),
    (".availability", "fraction", "ALG / armadores: días operativos al año (varada, mantenimiento)", "media"),
    (".draft_m", "m", "ALG / armadores (buques); batimetría Bloque 2 / INOCAR (nodos)", "fase posterior"),
    (".nm", "nm", "ALG: cartas náuticas o derrotas AIS", "alta"),
    ("ops.time.port.", "days", "OPG (Seporgalsa) / ALG: registro de tiempos por escala", "alta"),
    (".capacity_t_year", "t/year", "OPG / ALG: capacidad actual de muelle, patio y desconsolidación", "media"),
    ("net.unit.t_per_teu", "t/TEU", "Armadores / OPG: toneladas medias por TEU lleno", "alta"),
    ("net.barge.", "t/trip", "OPG / operadores de gabarras: flota, capacidad y estado", "alta"),
    ("ops.barge.", "hours", "OPG / ALG: ciclo de la gabarra (carga, travesía, descarga, regreso)", "alta"),
    ("ops.offshore.", "hours", "OPG / ALG: jornada de trabajo en el transbordo", "alta"),
    ("ops.crossing.", "t/day", "ALG / GAD Santa Cruz: capacidad del cruce del canal de Itabaca", "media"),
    ("out_coef", "ratio", "SPTMF / ABG: carga de retorno, vacíos y residuos por categoría", "media"),
]
EXTRA_REQUESTS = [
    # Recepción por tipo de carga en la terminal nueva (Javi, 16/12/2026): sin cuota, la refrigerada va con la carga media
    ("ops.recv.reefer.share", "fraction", "Cuota de carga refrigerada en la carga de entrada (se recibe justo antes del zarpe)",
     "ABG / SPTMF / navieras", "media"),
    # Alternativa 6 (Javi, 11/12/2026): troncal directo con hub en San Cristóbal o Santa Cruz
    ("ops.hub.abg_check_days", "days", "Tiempo de verificación de la ABG en el hub (cross-dock precintado, sin abrir la carga)", "ABG", "alta"),
    ("ops.feeder.deratting_days", "days", "Tiempo de preparación del feeder con desratización certificada", "ABG / armadores", "alta"),
    ("net.dist.route_factor", "ratio", "Factor de ruta sobre la distancia en línea recta (feeder desde Puerto Ayora)", "ALG / derrotero del INOCAR", "media"),
    ("ops.yard.capacity_t_year.sc_muelle", "t/year", "Capacidad del patio de San Cristóbal (carga propia + Isabela + Floreana en la alternativa 6)",
     "ALG / GAD San Cristóbal", "alta"),
    ("ops.yard.capacity_t_year.itabaca_muelle", "t/year", "Capacidad del patio de Itabaca como hub (alternativa 6 con hub en Santa Cruz)", "ALG", "media"),
    ("net.node.puerto_villamil.draft_m", "m", "Calado en el muelle de Puerto Villamil para el feeder", "Batimetría Bloque 2 / INOCAR", "alta"),
    ("net.node.puerto_velasco_ibarra.draft_m", "m", "Calado en el muelle de Puerto Velasco Ibarra para el feeder", "Batimetría Bloque 2 / INOCAR", "alta"),
    ("net.vessel.feeder.draft_m", "m", "Calado del feeder (referencia OIM «Zafer»: 4,5 m)", "ALG / armadores", "alta"),
    ("net.dist.puerto_ayora.puerto_velasco_ibarra.nm_straight", "nm", "Distancia Puerto Ayora – Puerto Velasco Ibarra (feeder desde Puerto Ayora)",
     "ALG / derrotero del INOCAR", "media"),
    ("ops.resilience.safety_stock_days", "days", "Stock de seguridad en días por isla (redundancia de la alternativa 6)", "ALG / ABG", "media"),
    ("ops.resilience.replacement_vessel_days", "days", "Días hasta tener un buque de sustitución si para uno del troncal", "ALG / armadores", "media"),
    ("fin.penalty.usd_per_day_unsupplied", "USD/day", "Penalización por día sin suministro (placeholder para B5)", "D&O / ALG", "baja"),
    ("mercado.roro_conro_80_120_teu", "—", "Disponibilidad en el mercado de RoRo o Con-Ro de 80–120 TEU con calado ≤4,5 m", "ALG / brokers", "alta"),
    ("abg.protocolo_cross_dock", "—", "Protocolo de cross-dock precintado aprobado por la ABG (preconsolidación por isla en PuertoGal)", "ABG", "alta"),
    ("tiempos.prensa", "days", "Estancia en islas 7,25 d (5 + 2,25, vacíos en paralelo) frente a 12–15 d de prensa: ¿esperas de inspección, "
     "clima o libre plática?", "ALG / visita de campo", "media"),
    ("gabarras.numero", "count", "Número de gabarras del OPC en San Cristóbal y en Santa Cruz", "Seporgalsa", "alta"),
    ("rotacion.retorno", "nm", "Distancia de regreso Itabaca–Guayaquil y de Guayaquil a Itabaca directo (cierra la rotación)", "ALG", "alta"),
    ("rotacion.atraque_guayaquil", "days", "Días del buque atracado en Caraguay o StoreOcean (el calendario de recepción es de 8–9 d)",
     "Seporgalsa / armadores", "alta"),
    ("buques.rs_pioneer", "na", "Papel de RS Pioneer (32.200 t y 11 escalas en 2025; 7 escalas en 2026) y Vertom Thea (9 escalas en 2025), "
     "ausentes de la lámina y de la lista de ALG", "ALG / SPTMF", "alta"),
    ("ruta3.carga", "t/year", "Ruta 3 (Isabella y Paola): ¿cómo llega a Isabela el 8 % de la carga (≈7.000 t) si en 2025 el Isabella llevó ≈4.460 t "
     "y Paola no tuvo escalas?", "ALG / SPTMF", "alta"),
    ("contenedores.reparto", "count", "185 / 65 contenedores por buque (74 / 26 %) frente a 60 / 32 % en toneladas: peso por contenedor por isla",
     "Seporgalsa / armadores", "media"),
    ("carretera.santa_cruz", "km", "Itabaca–Puerto Ayora: 48 km (lámina p. 6) o 39,7 km hasta los patios del CGREG (p. 1)", "ALG", "baja"),
    ("reparto.isla.sptmf", "fraction", "Cifras SPTMF sin redondear y año (hoy 60 / 32 / 8 / <1 %)", "SPTMF", "media"),
    ("unidad.carga", "fraction", "Reparto de la carga por unidad (contenedor, paletizada, suelta, rodada) por categoría", "ABG / armadores", "alta"),
    ("teu.t", "t/TEU", "Toneladas por TEU y por palé por categoría (conversión t → unidades)", "Armadores / OPG", "media"),
    ("gye.terminal.ubicacion", "na", "Ubicación candidata de la terminal nueva en Guayaquil (estuario o Posorja): fija distancias y calados",
     "MIT / ALG", "alta"),
    ("baltra.distancias", "nm", "Distancias de Baltra a Guayaquil, San Cristóbal, Isabela y Floreana (opción de hub)", "ALG", "media"),
    ("clima.san_cristobal", "days", "Días de parada de la grúa por viento y oleaje en el fondeo de Tijeretas", "Seporgalsa / INOCAR", "media"),
    ("retorno.volumen", "t/year", "Volumen y composición de la carga de retorno por buque y ruta; quién paga vacíos y residuos", "Armadores / OPC / ABG", "media"),
    ("baltra.uso_suelo", "na", "Suelo disponible en Baltra (FAE, aeropuerto, puerto de combustibles) y viabilidad de un hub", "MIT / DPNG / FAE", "media"),
    ("cruceros.aprovisionamiento", "t/year", "Puerto de aprovisionamiento de los cruceros (asignación de su carga)", "DPNG / armadores", "media"),
    ("sptmf.carga_por_escala", "t/call", "Pesos por escala con fecha (manifiestos o reservas por envío): calibrar la variabilidad de la carga por escala de B3 y el modelo de llegadas por envío (auditoría 1A)", "SPTMF / Seporgalsa", "alta"),
]


def _fmt(v):
    return None if isinstance(v, float) and math.isnan(v) else v


# ----------------------------------------------------------------- D1 mapas
def mermaid(tables: NetworkTables, ev=None, title: str = "") -> str:
    """Diagrama Mermaid de la red completa o de una configuración evaluada."""
    nodes = tables.nodes.set_index("id")
    links = ev.active_links if ev else list(tables.links["id"])
    origin = ev.origin if ev else ORIGIN_TOKEN
    style = {"maritimo_principal": "==>", "maritimo_feeder": "-->", "maritimo_ruta3": "-.->",
             "gabarra": "-->", "terrestre": "-->", "cruce_canal": "-->"}
    lines = ["flowchart LR"]
    used = set()
    for lid in links:
        lk = tables.link(lid)
        f, t = tables.ends(lid, origin, ev.origin_r3 if ev else None)[:2]
        used |= {f, t}
        lines.append(f"    {f} {style[lk['mode']]}|{lk['mode'].replace('maritimo_', '')}| {t}")
    for n in sorted(used):
        name = nodes.loc[n, "name"] if n in nodes.index else "Guayaquil (origen según la opción)"
        lines.insert(1, f'    {n}["{name}"]')
    new = [n for n in used if n in nodes.index and nodes.loc[n, "existing"] == "0"]
    if new:
        lines.append("    classDef nuevo fill:#fde9d9,stroke:#c0504d")
        lines.append(f"    class {','.join(sorted(new))} nuevo")
    return (f"%% {title}\n" if title else "") + "\n".join(lines)


def network_doc(tables: NetworkTables, reg: Registry) -> str:
    out = ["# B2 — Mapa de la red logística (D1)", "",
           f"Generado con `python -m gls.network` el {date.today():%d/%m/%Y} a partir de `data/inputs/network/`. "
           "Trazo grueso: buque principal; discontinuo: Ruta 3; nodos en rojo: infraestructura nueva.", "",
           "## Red completa (todas las opciones)", "", "```mermaid", mermaid(tables), "```", ""]
    for cid in tables.preset_ids:
        ev = evaluate(tables, tables.preset(cid))
        label = tables.alternatives.set_index("config_id").loc[cid, "label"]
        out += [f"## {cid}: {label}", "", f"Estado: **{', '.join(ev.conditions)}**. "
                + "; ".join(f"{k} = {v}" for k, v in ev.config.items()), ""]
        if ev.studies:
            out += [f"- {s}" for s in ev.studies] + [""]
        out += ["```mermaid", mermaid(tables, ev, cid), "```", ""]
    return "\n".join(out)


# ---------------------------------------------------------- D2 peticiones
def data_requests(tables: NetworkTables, plans: dict) -> pd.DataFrame:
    rows = {}
    for cid, p in plans.items():
        for pid, purpose in p.pending_inputs.items():
            r = rows.setdefault(pid, {"id": pid, "purpose": purpose, "needed_by": []})
            r["needed_by"].append(cid)
    out = []
    for r in rows.values():
        unit, src, prio = "", "Por identificar", "media"
        for frag, u, s, pr in REQUEST_KINDS:
            if frag in r["id"]:
                unit, src, prio = u, s, pr
                break
        if "A" in r["needed_by"] and prio != "fase posterior":   # calados: fase posterior (ALG, 23/11/2026)
            prio = "alta"
        out.append({"id": r["id"], "unit": unit, "purpose": r["purpose"], "needed_by": ";".join(r["needed_by"]),
                    "pending_source": src, "priority": prio, "status": "pendiente"})
    for pid, unit, purpose, src, prio in EXTRA_REQUESTS:
        out.append({"id": pid, "unit": unit, "purpose": purpose, "needed_by": "todas", "pending_source": src,
                    "priority": prio, "status": "pendiente"})
    df = pd.DataFrame(out)
    df["_o"] = df["priority"].map({"alta": 0, "media": 1, "baja": 2}).fillna(3)
    return df.sort_values(["_o", "id"]).drop(columns="_o").reset_index(drop=True)


# ---------------------------------------------------- D3 y D4 matrices
def alternatives_matrix(tables: NetworkTables, plans: dict) -> pd.DataFrame:
    rows = []
    for d in tables.decision_names:
        for o in tables.options(d):
            r = {"decisión": d, "opción": o, "descripción": tables.option(d, o)["label"]}
            for cid, p in plans.items():
                r[cid] = "●" if p.config.get(d) == o else ""
            rows.append(r)
    for key in ("status", "conditions", "studies", "infra"):
        r = {"decisión": "resultado", "opción": key, "descripción": ""}
        for cid, p in plans.items():
            r[cid] = {"status": p.status, "conditions": ", ".join(p.conditions),
                      "studies": "; ".join(s.split(":")[0] for s in p.studies),
                      "infra": "; ".join(f"{i['decision']}={i['option']}" for i in p.infra_needs)}[key]
        rows.append(r)
    return pd.DataFrame(rows)


def pairwise_matrix(tables: NetworkTables) -> pd.DataFrame:
    """Compatibilidad entre pares de opciones según las reglas de dos condiciones como máximo.

    Las incompatibilidades por capacidad física (p. ej. buque RoRo sin rampa) dependen de
    tres o más decisiones y se comprueban en la evaluación completa (hoja Exploración)."""
    opts = [(d, o) for d in tables.decision_names for o in tables.options(d)]
    labels = [f"{d}={o}" for d, o in opts]
    m = pd.DataFrame("", index=labels, columns=labels)
    for (d1, o1), (d2, o2) in itertools.combinations(opts, 2):
        if d1 == d2:
            continue
        st = "viable"
        for r, when in tables.parsed_rules:
            if set(when) <= {d1, d2} and matches(when, {d1: o1, d2: o2}):
                st = r["status"] if SEVERITY.index(r["status"]) > SEVERITY.index(st) else st
        if st != "viable":
            m.loc[f"{d1}={o1}", f"{d2}={o2}"] = m.loc[f"{d2}={o2}", f"{d1}={o1}"] = st
    for lab in labels:
        m.loc[lab, lab] = "—"
    return m.reset_index(names="opción")


def vessel_matrix(tables: NetworkTables) -> pd.DataFrame:
    """Qué exige cada tipo de buque frente a lo que ofrece cada opción de infraestructura."""
    rows = []
    for v in tables.vessel_types.to_dict("records"):
        rows.append({"tipo": v["type"], "rol": v["role"], "unidades": v["cargo_units"],
                     "exige en origen": v["needs_at_origin"], "exige en atraque directo": v["needs_at_direct_berth"],
                     "transbordo en fondeo": "sí" if v["offshore_transfer_ok"] == "1" else "no"})
    return pd.DataFrame(rows)


# ------------------------------------------------------------- resultados
def results_table(plans: dict) -> pd.DataFrame:
    rows = []
    for cid, p in plans.items():
        for v in p.vessels:
            rows.append({"config": cid, "familia": p.family, "estado": p.status, "rol": v["role"], "tipo": v["type"],
                         "islas": ", ".join(v["islands"]), "t/año diseño": _fmt(v["t_year"]),
                         "t/escala": _fmt(v["payload_t"]), "escalas/año base": _fmt(v.get("calls_year_base")),
                         "escalas/año diseño": _fmt(v["calls_year"]), "intervalo (d)": _fmt(v["interval_days"]),
                         "rotación (d)": _fmt(v["rotation_days"]), "buques": _fmt(v["vessels"]),
                         "pendientes": len(p.pending_inputs)})
    return pd.DataFrame(rows)


def flows_table(plans: dict) -> pd.DataFrame:
    rows = []
    for cid, p in plans.items():
        for leg in p.legs:
            rows.append({"config": cid, "enlace": leg["link"], "de": leg["from"], "a": leg["to"], "modo": leg["mode"],
                         "vehículo": MODE_VESSEL_ROLE.get(leg["mode"], leg["mode"]),
                         "t/año base": _fmt(leg["t_year_base"]), "t/año diseño": _fmt(leg["t_year_design"])})
    return pd.DataFrame(rows)


def exploration_table(tables: NetworkTables) -> pd.DataFrame:
    rows = []
    for ev in explore(tables):
        rows.append({**ev.config, "estado": ev.status, "condiciones": ", ".join(ev.conditions),
                     "estudios": "; ".join(s.split(":")[0] for s in ev.studies),
                     "inversiones": len(ev.investments)})
    return pd.DataFrame(rows)


def registry_table(reg: Registry) -> pd.DataFrame:
    keep = ["id", "name", "unit", "base", "low", "high", "source", "year", "status", "method", "pending_request", "notes"]
    rows = [{k: getattr(p, k) for k in keep} for p in reg.params if p.id.startswith(("net.", "ops."))]
    return pd.DataFrame(rows)


def write_excel(path, sheets: dict[str, pd.DataFrame]) -> None:
    from openpyxl.styles import Alignment, Font, PatternFill

    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name[:31], index=False)
            ws = xw.sheets[name[:31]]
            for c in ws[1]:
                c.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="0070C0")
                c.alignment = Alignment(wrap_text=True, vertical="center")
            for col in ws.columns:
                w = max((len(str(c.value)) for c in col if c.value is not None), default=8)
                ws.column_dimensions[col[0].column_letter].width = min(max(10, w + 2), 60)
            ws.freeze_panes = "B2"
