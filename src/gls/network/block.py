"""B2 Alternativas y red: de una configuración (decisiones independientes) a un plan de servicio.

Entradas: registro, id del caso (`alternatives.csv`: alternativa de inversión × tipo de buque; el dashboard
puede pasar la configuración ya resuelta), demanda anual de entrada por isla del año base (calibración) y de diseño
(fase de dimensionamiento del orquestador). No modifica la demanda de B1.
"""
from __future__ import annotations

from gls.config.network_tables import NetworkTables, load_network_tables
from gls.config.registry import Registry
from gls.contracts import ServicePlan

from .engine import evaluate
from .sizing import size


def resolve_config(tables: NetworkTables, alternative: str, config: dict[str, str] | None = None) -> tuple[dict, str]:
    """Configuración y alternativa de inversión (1–4): la que se pasa o la del caso de alternatives.csv."""
    if config:
        cfg = dict(config)
        family = cfg.pop("family", None) or (tables.preset_family(cfg.pop("base")) if "base" in cfg else alternative[:1])
        return cfg, family
    return tables.preset(alternative), tables.preset_family(alternative)


def run(reg: Registry, alternative: str, iteration: int, annual_demand_t: dict[str, float],
        design_demand_t: dict[str, float] | None = None, config: dict[str, str] | None = None,
        tables: NetworkTables | None = None) -> ServicePlan:
    tables = tables or load_network_tables()
    cfg, family = resolve_config(tables, alternative, config)
    ev = evaluate(tables, cfg)
    base = size(reg, tables, ev, annual_demand_t)
    des = size(reg, tables, ev, design_demand_t or annual_demand_t)
    legs = []
    for lid in ev.active_links:
        f, t, mode = tables.ends(lid, ev.origin or "ORIGEN", ev.origin_r3)
        legs.append({"link": lid, "from": f, "to": t, "mode": mode,
                     "t_year_base": base.link_flows_t.get(lid, 0.0), "t_year_design": des.link_flows_t.get(lid, 0.0)})
    for vb, vd in zip(base.vessels, des.vessels):
        vd["calls_year_base"], vd["vessels_base"] = vb["calls_year"], vb["vessels"]
    main = next((v for v in des.vessels if v["role"] == "principal"), None)
    violations = ev.violations + des.violations
    status = "inviable" if violations else ev.status
    return ServicePlan(
        alternative=alternative, iteration=iteration, legs=legs, vessels=des.vessels,
        frequency_per_month=sum(v["frequency_per_month"] for v in des.vessels if v["role"] == "principal") if main else float("nan"),
        cargo_unit=tables.vessel(ev.vessel_types["principal"])["cargo_units"] if ev.vessel_types else None,
        intra_island=des.barges + des.crossings, stub=False, family=family, config=cfg, status=status,
        conditions=(["inviable"] if violations and "inviable" not in ev.conditions else []) + ev.conditions,
        violations=violations, studies=ev.studies, redundant=ev.redundant, origin=ev.origin, origin_r3=ev.origin_r3,
        active_nodes=ev.active_nodes, active_links=ev.active_links, routes=ev.routes, node_flows_t=des.node_flows_t,
        infra_needs=des.infra, calibration=base.calibration, notes=sorted(set(base.notes + des.notes)),
        pending_inputs={**base.pending, **des.pending},
    )
