"""Motor de configuración de red de B2: compone una configuración a partir de decisiones
independientes, comprueba su compatibilidad física y regulatoria y resuelve las rutas.

Una configuración es un diccionario {decisión: opción} (p. ej. `guayaquil: G2`,
`buque_principal: multiproposito`, `op_sc: offshore_optimizado` …). No hay escenarios
codificados: las alternativas predefinidas de `alternatives.csv` son solo combinaciones
con nombre, y cualquier otra combinación se evalúa igual.

Estados (de más a menos grave): inviable > requiere_estudio > condicionado_inversion > viable.
- inviable: incumple una regla explícita, una capacidad física exigida no está disponible
  (p. ej. buque RoRo sin rampa) o alguna isla no tiene ruta modelada.
- requiere_estudio: viable sobre el papel, pero depende de estudios ambientales,
  regulatorios o batimétricos.
- condicionado_inversion: exige inversiones en infraestructura o flota de transbordo.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from gls.config.network_tables import MODE_VESSEL_ROLE, ORIGIN_TOKEN, NetworkTables, matches, split
from gls.config.vocab import DESTINATION_ISLANDS

SEVERITY = ("viable", "condicionado_inversion", "requiere_estudio", "inviable")


@dataclass
class Evaluation:
    config: dict[str, str]
    status: str = "viable"
    violations: list[str] = field(default_factory=list)      # motivos de inviabilidad
    studies: list[str] = field(default_factory=list)         # estudios exigidos
    investments: list[dict] = field(default_factory=list)    # opciones con inversión
    provided: set[str] = field(default_factory=set)          # capacidades disponibles (cap@nodo)
    origin: str | None = None
    origin_r3: str | None = None                                  # origen propio de la Ruta 3 (si lo hay)
    routes: dict[str, list[str]] = field(default_factory=dict)   # isla o retorno → enlaces
    route_ids: dict[str, str] = field(default_factory=dict)
    active_nodes: list[str] = field(default_factory=list)
    active_links: list[str] = field(default_factory=list)
    vessel_types: dict[str, str] = field(default_factory=dict)   # rol → tipo
    governing: dict[str, tuple[str, str]] = field(default_factory=dict)  # nodo → (decisión, opción)
    required: set[str] = field(default_factory=set)          # capacidades exigidas (cap@nodo)
    redundant: list[str] = field(default_factory=list)       # inversiones que nada utiliza
    variants: dict[str, "Evaluation"] = field(default_factory=dict)  # itinerario mixto: una evaluación por itinerario puro

    @property
    def conditions(self) -> list[str]:
        """Todas las condiciones que aplican (no solo la más grave)."""
        out = []
        if self.violations:
            out.append("inviable")
        if self.studies:
            out.append("requiere_estudio")
        if self.investments:
            out.append("condicionado_inversion")
        return out or ["viable"]

    @property
    def feasible(self) -> bool:
        return self.status != "inviable"


def _worse(a: str, b: str) -> str:
    return a if SEVERITY.index(a) >= SEVERITY.index(b) else b


def _resolve(tables: NetworkTables, lid: str, ev: "Evaluation") -> tuple[str, str, str]:
    return tables.ends(lid, ev.origin, ev.origin_r3)


def complete(tables: NetworkTables, config: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """Valida que la configuración tenga una opción válida en cada decisión."""
    issues = []
    for k in config:
        if k not in tables.decision_names:
            issues.append(f"Decisión '{k}' no existe")
    for d in tables.decision_names:
        if d not in config:
            issues.append(f"Falta la decisión '{d}'")
        elif config[d] not in tables.options(d):
            issues.append(f"'{config[d]}' no es una opción de '{d}' ({', '.join(tables.options(d))})")
    return dict(config), issues


def evaluate(tables: NetworkTables, config: dict[str, str]) -> Evaluation:
    """Evalúa una configuración. Con itinerario mixto (opción con transfer = mixto) evalúa cada
    itinerario puro de la decisión y une el resultado: unos viajes hacen las dos islas y otros una."""
    itin = tables.decisions_with_role("itinerary")
    if itin and config.get(itin[0]) in tables.options(itin[0]) and tables.option(itin[0], config[itin[0]])["transfer"] == "mixto":
        return _evaluate_mixed(tables, config, itin[0])
    return _evaluate_pure(tables, config)


def _evaluate_mixed(tables: NetworkTables, config: dict[str, str], dec: str) -> Evaluation:
    pures = [o for o in tables.options(dec) if tables.option(dec, o)["transfer"] not in ("mixto", "")]
    evs = {o: _evaluate_pure(tables, {**config, dec: o}) for o in pures}
    ev = _evaluate_pure(tables, config, check_routes=False)       # reglas propias del mixto (p. ej. con hub)
    ev.variants = evs
    ev.routes, ev.route_ids = {}, {}
    for o, e in evs.items():
        ev.violations += [f"[{o}] {v}" for v in e.violations]
        ev.studies += [s for s in e.studies if s not in ev.studies]
        ev.redundant = sorted(set(ev.redundant) & set(e.redundant)) if ev.redundant else list(e.redundant)
        ev.routes.update({f"{k}|{o}": p for k, p in e.routes.items()})
        ev.route_ids.update({f"{k}|{o}": r for k, r in e.route_ids.items()})
        ev.active_nodes = list(dict.fromkeys(ev.active_nodes + e.active_nodes))
        ev.active_links = list(dict.fromkeys(ev.active_links + e.active_links))
        ev.required |= e.required
        ev.governing.update(e.governing)
    ev.redundant = sorted(set.intersection(*(set(e.redundant) for e in evs.values()))) if evs else []
    status = "viable"
    if ev.investments:
        status = _worse(status, "condicionado_inversion")
    if ev.studies:
        status = _worse(status, "requiere_estudio")
    if ev.violations:
        status = "inviable"
    ev.status = status
    return ev


def _evaluate_pure(tables: NetworkTables, config: dict[str, str], check_routes: bool = True) -> Evaluation:
    config, issues = complete(tables, config)
    ev = Evaluation(config=config)
    if issues:
        ev.status, ev.violations = "inviable", issues
        return ev

    rows = {d: tables.option(d, config[d]) for d in tables.decision_names}
    nodes, links = [], []
    for d, r in rows.items():
        ev.provided |= set(split(r["provides"]))
        nodes += split(r["activates_nodes"])
        links += split(r["activates_links"])
        for n in split(r["stop_node"]):
            ev.governing[n] = (d, r["option"])
        if r["origin"] and r["role"] == "ruta3_origin":
            ev.origin_r3 = r["origin"]
        elif r["origin"]:
            ev.origin = r["origin"]
        if r["investment"] == "1":
            ev.investments.append({"decision": d, "option": r["option"], "label": r["label"],
                                   "capabilities": split(r["provides"])})
    # Parámetros de los puertos de origen: con la opción de Guayaquil o, para la Ruta 3 desde un muelle que
    # esa opción ya no usa, con la operación actual de ese muelle (NetworkTables.origin_option).
    for n in (ev.origin, ev.origin_r3):
        if n and n not in ev.governing:
            opt = tables.origin_option(config, n)
            dec = next((d for d in tables.decisions_with_role("origin") if opt in tables.options(d)),
                       next(iter(tables.decisions_with_role("ruta3_origin")), ""))
            ev.governing[n] = (dec, opt)
    # Atraque en el origen: lo da la opción de Guayaquil.
    main_dec = tables.decisions_with_role("main_vessel")[0]  # una sola decisión de buque principal
    ev.vessel_types = {"principal": config[main_dec], "ruta3": "ruta3", "feeder": "feeder"}

    def fail(msg):
        ev.violations.append(msg)

    # 1) Reglas explícitas
    for r, when in tables.parsed_rules:
        if matches(when, config):
            if r["status"] == "inviable":
                fail(f"{r['id']}: {r['reason']}")
            else:
                ev.studies.append(f"{r['id']}: {r['reason']}")

    # 2) Rutas por isla y retornos
    for r, when in tables.parsed_routes:
        if matches(when, config):
            key = r["island"] if r["island"] != "retorno" else f"retorno:{r['id']}"
            if key in ev.routes:
                fail(f"Isla {key}: más de una ruta modelada ({ev.route_ids[key]}, {r['id']})")
            ev.routes[key] = r["path"].split(">")
            ev.route_ids[key] = r["id"]
    for i in DESTINATION_ISLANDS if check_routes else ():
        if i not in ev.routes:
            fail(f"Isla {i}: ninguna ruta modelada para esta combinación")

    # 3) Capacidades físicas exigidas por las opciones y por los buques
    required: list[tuple[str, str]] = []                                  # (capacidad@nodo, quién la exige)
    for d, r in rows.items():
        required += [(c, f"{d}={r['option']}") for c in split(r["requires"])]
    for path in ev.routes.values():
        for lid in path:
            f, t, mode = _resolve(tables, lid, ev)
            links.append(lid)
            nodes += [f, t]
            role = MODE_VESSEL_ROLE.get(mode)
            if role is None:
                continue
            vt = tables.vessel(ev.vessel_types[role])
            who = f"buque {role} ({ev.vessel_types[role]})"
            if f in (ev.origin, ev.origin_r3):
                required += [(f"{c}@{f}", who) for c in split(vt["needs_at_origin"])]
            kind = tables.node(t)["kind"]
            if t in (ev.origin, ev.origin_r3):
                continue
            if kind == "fondeo":
                if vt["offshore_transfer_ok"] != "1":
                    fail(f"{who}: no puede transbordar en el fondeo {t}")
            else:
                required += [(f"{c}@{t}", who) for c in split(vt["needs_at_direct_berth"])]
    for cap, who in dict.fromkeys(required):
        if cap not in ev.provided:
            fail(f"{who} exige '{cap}', que ninguna opción elegida ofrece")
    ev.required = {c for c, _ in required}

    # 4) Inversiones redundantes (nada usa lo que ofrecen): configuración dominada
    modes = {tables.link(lid)["mode"] for lid in links}
    for inv in ev.investments:
        caps = inv["capabilities"]
        role = rows[inv["decision"]]["role"]
        used = any(c in ev.required for c in caps) if caps else (role != "transfer_fleet" or "gabarra" in modes)
        if role in ("origin", "ruta3_origin"):
            used = True      # la terminal de origen siempre se usa
        if not used:
            ev.redundant.append(f"{inv['decision']}={inv['option']}")

    ev.active_nodes = list(dict.fromkeys(n for n in nodes if n))
    ev.active_links = list(dict.fromkeys(links))
    status = "viable"
    if ev.investments:
        status = _worse(status, "condicionado_inversion")
    if ev.studies:
        status = _worse(status, "requiere_estudio")
    if ev.violations:
        status = "inviable"
    ev.status = status
    return ev


def enumerate_configs(tables: NetworkTables, fixed: dict[str, str] | None = None):
    """Todas las combinaciones de opciones (con las decisiones de `fixed` fijadas)."""
    fixed = fixed or {}
    names = tables.decision_names
    pools = [[fixed[d]] if d in fixed else tables.options(d) for d in names]
    for combo in itertools.product(*pools):
        yield dict(zip(names, combo))


def explore(tables: NetworkTables, fixed: dict[str, str] | None = None, feasible_only: bool = True,
            skip_redundant: bool = True):
    """Generador de configuraciones evaluadas.

    Por defecto descarta las inviables y las dominadas (con inversiones que nada utiliza,
    p. ej. una rampa RoRo en una isla que sigue operando en fondeo)."""
    for cfg in enumerate_configs(tables, fixed):
        ev = evaluate(tables, cfg)
        if feasible_only and not ev.feasible:
            continue
        if skip_redundant and ev.redundant:
            continue
        yield ev
