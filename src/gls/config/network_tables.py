"""Tablas de la red logística de B2 (`data/inputs/network/`).

Son datos estructurales (qué nodos, enlaces, decisiones, opciones y reglas existen),
no parámetros numéricos: estos viven en el registro (`net.*`, `ops.*`). Cada tabla
lleva fuente y estado.

- nodes.csv: nodos (puertos, fondeos, centros de desconsolidación, hub).
- links.csv: enlaces dirigidos con modo (marítimo principal, feeder, Ruta 3, gabarra,
  terrestre, cruce del canal). `ORIGEN` es el puerto de Guayaquil que fija la decisión
  `guayaquil`; en los enlaces de la Ruta 3 (`maritimo_ruta3`) es el que fija la decisión
  `origen_ruta3` si elige un muelle propio (p. ej. Caraguay o StoreOcean cuando la terminal
  nueva de PuertoGal es solo RoRo y no atiende la carga paletizada).
- decisions.csv: decisiones independientes y sus opciones, con lo que cada opción
  activa, ofrece (`provides`: capacidades `capacidad@nodo`) y exige (`requires`).
- vessel_types.csv: tipos de buque con sus exigencias en origen y en atraque directo,
  y si pueden transbordar en fondeo.
- rules.csv: reglas explícitas de compatibilidad (inviable o requiere estudio).
- routes.csv: ruta (secuencia de enlaces) de cada isla según la configuración.
- alternatives.csv: configuraciones predefinidas (familias A–D y variantes).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .paths import DATA_DIR

NETWORK_DIR = DATA_DIR / "inputs" / "network"
ORIGIN_TOKEN = "ORIGEN"

REQUIRED_COLUMNS = {
    "nodes": {"id", "name", "island", "kind", "existing", "source", "status"},
    "links": {"id", "from", "to", "mode", "existing", "source", "status"},
    "decisions": {"decision", "role", "option", "label", "island", "stop_node", "transfer", "origin",
                  "activates_nodes", "activates_links", "provides", "requires", "investment", "source", "status"},
    "vessel_types": {"type", "role", "cargo_units", "needs_at_origin", "needs_at_direct_berth",
                     "offshore_transfer_ok", "source", "status"},
    "rules": {"id", "when", "status", "reason", "source"},
    "routes": {"id", "island", "when", "path"},
    "alternatives": {"config_id", "family", "label", "source", "status"},
}
ROLES = frozenset({"origin", "main_vessel", "itinerary", "island_op", "island_infra", "hub", "ruta3", "ruta3_origin",
                   "transfer_fleet"})
RULE_STATUSES = ("inviable", "requiere_estudio")
LINK_MODES = frozenset({"maritimo_principal", "maritimo_feeder", "maritimo_ruta3", "gabarra", "terrestre", "cruce_canal"})
# Rol del buque que recorre cada modo marítimo (vocabulario, no parámetro).
MODE_VESSEL_ROLE = {"maritimo_principal": "principal", "maritimo_feeder": "feeder", "maritimo_ruta3": "ruta3"}


def split(s: str) -> list[str]:
    return [x for x in str(s).split(";") if x]


def link_ends(lk: dict, origin: str | None, origin_r3: str | None = None) -> tuple[str, str]:
    """Extremos de un enlace con `ORIGEN` resuelto: el origen de la Ruta 3 en sus enlaces, si tiene uno propio."""
    o = origin_r3 if (origin_r3 and lk["mode"] == "maritimo_ruta3") else origin
    return tuple(o if x == ORIGIN_TOKEN else x for x in (lk["from"], lk["to"]))


def parse_when(s: str) -> dict[str, set[str]]:
    """'a=x|y;b=z' → {'a': {'x','y'}, 'b': {'z'}}."""
    out = {}
    for part in split(s):
        k, v = part.split("=", 1)
        out[k.strip()] = set(v.split("|"))
    return out


def matches(when: dict[str, set[str]], config: dict[str, str]) -> bool:
    return all(config.get(k) in v for k, v in when.items())


@dataclass
class NetworkTables:
    nodes: pd.DataFrame
    links: pd.DataFrame
    decisions: pd.DataFrame
    vessel_types: pd.DataFrame
    rules: pd.DataFrame
    routes: pd.DataFrame
    alternatives: pd.DataFrame
    path: Path = NETWORK_DIR
    issues: list[str] = field(default_factory=list)

    # ------------------------------------------------------------------ accesos
    def __post_init__(self):
        self._options = {(r["decision"], r["option"]): r for r in self.decisions.to_dict("records")}
        self._links = {r["id"]: r for r in self.links.to_dict("records")}
        self._nodes = {r["id"]: r for r in self.nodes.to_dict("records")}
        self._vessels = {r["type"]: r for r in self.vessel_types.to_dict("records")}
        try:
            self.parsed_rules = [(r, parse_when(r["when"])) for r in self.rules.to_dict("records")]
            self.parsed_routes = [(r, parse_when(r["when"])) for r in self.routes.to_dict("records")]
        except ValueError:
            self.parsed_rules, self.parsed_routes = [], []
            self.issues.append("Condición mal formada en rules.csv o routes.csv")

    @property
    def decision_names(self) -> list[str]:
        return list(dict.fromkeys(self.decisions["decision"]))

    def options(self, decision: str) -> list[str]:
        return [o for (d, o) in self._options if d == decision]

    def option(self, decision: str, option: str) -> dict:
        try:
            return self._options[(decision, option)]
        except KeyError:
            raise KeyError(f"Opción '{option}' no existe en la decisión '{decision}'") from None

    def decisions_with_role(self, role: str) -> list[str]:
        return list(dict.fromkeys(self.decisions.loc[self.decisions["role"] == role, "decision"]))

    def ends(self, lid: str, origin: str | None, origin_r3: str | None = None) -> tuple[str, str, str]:
        """(desde, hasta, modo) del enlace con el origen resuelto (ver `link_ends`)."""
        lk = self.link(lid)
        return (*link_ends(lk, origin, origin_r3), lk["mode"])

    def origin_option(self, config: dict[str, str], node: str) -> str:
        """Opción con la que se leen los parámetros de un puerto de origen: la de Guayaquil si ese es su origen;
        si no (Ruta 3 desde un muelle que la opción de Guayaquil ya no usa), la opción sin inversión de Guayaquil
        con ese origen (la operación actual); si no hay ninguna, la opción de `origen_ruta3`."""
        orig = self.decisions_with_role("origin")
        for d in orig:
            if self.option(d, config[d])["origin"] == node:
                return config[d]
        for d in orig:
            for o in self.options(d):
                r = self.option(d, o)
                if r["origin"] == node and r["investment"] == "0":
                    return o
        for d in self.decisions_with_role("ruta3_origin"):
            if config.get(d) in self.options(d) and self.option(d, config[d])["origin"] == node:
                return config[d]
        return ""

    def link(self, lid: str) -> dict:
        return self._links[lid]

    def node(self, nid: str) -> dict:
        return self._nodes[nid]

    def vessel(self, vtype: str) -> dict:
        return self._vessels[vtype]

    def preset(self, config_id: str) -> dict[str, str]:
        r = self.alternatives[self.alternatives["config_id"] == config_id]
        if r.empty:
            raise KeyError(f"Configuración '{config_id}' no está en alternatives.csv")
        return {d: r.iloc[0][d] for d in self.decision_names}

    def preset_family(self, config_id: str) -> str:
        return self.alternatives.set_index("config_id").loc[config_id, "family"]

    @property
    def preset_ids(self) -> list[str]:
        return list(self.alternatives["config_id"])

    @property
    def menu_ids(self) -> list[str]:
        """Escenarios predeterminados del menú (columna `menu` = 1), en su orden; el resto son técnicos (calibración)."""
        a = self.alternatives
        if "menu" not in a.columns:
            return self.preset_ids
        m = a[a["menu"].astype(str) == "1"].copy()
        m["_o"] = pd.to_numeric(m.get("orden"), errors="coerce")
        return list(m.sort_values("_o")["config_id"])

    def preset_label(self, config_id: str) -> str:
        r = self.alternatives.set_index("config_id").loc[config_id]
        return str(r.get("short") or "") or f"{config_id} · {r['label']}"

    # --------------------------------------------------------------- validación
    def validate(self) -> list[str]:
        iss = list(self.issues)
        for name, cols in REQUIRED_COLUMNS.items():
            missing = cols - set(getattr(self, name).columns)
            if missing:
                iss.append(f"{name}.csv: faltan columnas {sorted(missing)}")
        if iss:
            return iss
        nodes = set(self.nodes["id"])
        links = self.links.set_index("id")
        for t in ("nodes", "links"):
            dup = getattr(self, t)["id"][getattr(self, t)["id"].duplicated()].tolist()
            iss += [f"{t}.csv: id duplicado {d}" for d in dup]
        for _, l in self.links.iterrows():
            for end in (l["from"], l["to"]):
                if end != ORIGIN_TOKEN and end not in nodes:
                    iss.append(f"links.csv {l['id']}: nodo '{end}' no existe")
            if l["mode"] not in LINK_MODES:
                iss.append(f"links.csv {l['id']}: modo '{l['mode']}' no válido")
        for _, d in self.decisions.iterrows():
            tag = f"decisions.csv {d['decision']}={d['option']}"
            if d["role"] not in ROLES:
                iss.append(f"{tag}: rol '{d['role']}' no válido")
            for n in split(d["activates_nodes"]) + split(d["stop_node"]) + ([d["origin"]] if d["origin"] else []):
                if n not in nodes:
                    iss.append(f"{tag}: nodo '{n}' no existe")
            for lk in split(d["activates_links"]):
                if lk not in links.index:
                    iss.append(f"{tag}: enlace '{lk}' no existe")
            for cap in split(d["provides"]) + split(d["requires"]):
                if "@" not in cap or cap.split("@")[1] not in nodes:
                    iss.append(f"{tag}: capacidad '{cap}' mal formada (capacidad@nodo)")
        dup = self.decisions[self.decisions.duplicated(["decision", "option"])]
        iss += [f"decisions.csv: opción duplicada {r.decision}={r.option}" for r in dup.itertuples()]
        for dn in self.decisions_with_role("origin"):
            iss += [f"decisions.csv {dn}={o}: opción de origen sin nodo de origen"
                    for o in self.options(dn) if not self.option(dn, o)["origin"]]
        mv = self.decisions_with_role("main_vessel")
        for dn in mv:
            for o in self.options(dn):
                if o not in set(self.vessel_types["type"]):
                    iss.append(f"decisions.csv {dn}={o}: tipo de buque sin fila en vessel_types.csv")
        for _, r in self.rules.iterrows():
            if r["status"] not in RULE_STATUSES:
                iss.append(f"rules.csv {r['id']}: estado '{r['status']}' no válido")
            iss += self._check_when(f"rules.csv {r['id']}", r["when"])
        for _, r in self.routes.iterrows():
            iss += self._check_when(f"routes.csv {r['id']}", r["when"])
            path = r["path"].split(">")
            for lk in path:
                if lk not in links.index:
                    iss.append(f"routes.csv {r['id']}: enlace '{lk}' no existe")
            if all(lk in links.index for lk in path):
                for a, b in zip(path, path[1:]):
                    if links.loc[a, "to"] != links.loc[b, "from"]:
                        iss.append(f"routes.csv {r['id']}: {a} termina en {links.loc[a, 'to']} y {b} sale de {links.loc[b, 'from']}")
        for _, a in self.alternatives.iterrows():
            for dn in self.decision_names:
                if dn not in a or a[dn] not in self.options(dn):
                    iss.append(f"alternatives.csv {a['config_id']}: {dn}='{a.get(dn, '')}' no es una opción válida")
        return iss

    def _check_when(self, tag: str, when: str) -> list[str]:
        iss = []
        try:
            w = parse_when(when)
        except ValueError:
            return [f"{tag}: condición mal formada '{when}'"]
        for k, vs in w.items():
            if k not in self.decision_names:
                iss.append(f"{tag}: decisión '{k}' no existe")
                continue
            iss += [f"{tag}: opción '{v}' no existe en '{k}'" for v in vs if v not in self.options(k)]
        return iss


SIMPLE_CHOICES = NETWORK_DIR / "simple_choices.csv"
SIMPLE_DIMENSIONS = ("guayaquil", "maritimo", "galapagos")


def simple_options(path: Path | str = SIMPLE_CHOICES) -> dict[str, list[tuple[str, str]]]:
    """Opciones de las tres decisiones del modo estándar: {dimensión: [(opción, etiqueta)]} en su orden."""
    t = pd.read_csv(path, dtype=str, keep_default_na=False)
    t = t[t["label"] != ""].copy()
    t["_o"] = pd.to_numeric(t["orden"], errors="coerce")
    return {d: [(r.option, r.label) for r in t[t["dimension"] == d].sort_values("_o").itertuples()] for d in SIMPLE_DIMENSIONS}


def compose(choice: dict[str, str], path: Path | str = SIMPLE_CHOICES) -> dict[str, str]:
    """Configuración de B2 a partir de las tres decisiones (Guayaquil, transporte marítimo, Galápagos).
    Se aplican en ese orden; una fila con `when` solo se aplica si la configuración ya cumple la condición."""
    t = pd.read_csv(path, dtype=str, keep_default_na=False)
    cfg: dict[str, str] = {}
    for d in SIMPLE_DIMENSIONS:
        rows = t[(t["dimension"] == d) & (t["option"] == choice[d])]
        if rows.empty:
            raise KeyError(f"Opción '{choice[d]}' no está en {d}")
        for r in rows.sort_values("when").itertuples():         # primero las filas sin condición
            if r.when and not matches(parse_when(r.when), cfg):
                continue
            for part in split(r.patch):
                k, v = part.split("=", 1)
                cfg[k] = v
    return cfg


def load_network_tables(path: Path | str = NETWORK_DIR) -> NetworkTables:
    path = Path(path)
    frames, issues = {}, []
    for name in REQUIRED_COLUMNS:
        f = path / f"{name}.csv"
        if not f.exists():
            issues.append(f"No existe {f}")
            frames[name] = pd.DataFrame(columns=sorted(REQUIRED_COLUMNS[name]))
            continue
        frames[name] = pd.read_csv(f, dtype=str, keep_default_na=False)
    return NetworkTables(**frames, path=path, issues=issues)


BAY_RADIUS_KM = 2.0     # muelle y fondeo de una misma bahía: la derrota del KML a uno vale para el otro


def same_bay(nid: str, tables: "NetworkTables | None" = None) -> list[str]:
    """Nodos marítimos de la misma isla a menos de BAY_RADIUS_KM (p. ej. muelle de Puerto Baquerizo ↔ fondeo de
    San Cristóbal). Sirve para leer la distancia de una derrota del KML trazada desde el otro punto de la bahía."""
    import math

    tb = tables or _default_tables()
    nodes = tb.nodes.set_index("id")
    if nid not in nodes.index or not nodes.loc[nid, "lat"]:
        return []
    la, lo = float(nodes.loc[nid, "lat"]), float(nodes.loc[nid, "lon"])
    out = []
    for oid, r in nodes.iterrows():
        if oid == nid or r["island"] != nodes.loc[nid, "island"] or r["kind"] not in ("fondeo", "puerto_isla", "hub") or not r["lat"]:
            continue
        la2, lo2 = float(r["lat"]), float(r["lon"])
        h = math.sin(math.radians(la2 - la) / 2) ** 2 + math.cos(math.radians(la)) * math.cos(math.radians(la2)) * math.sin(math.radians(lo2 - lo) / 2) ** 2
        if 2 * 6371.0 * math.asin(math.sqrt(h)) <= BAY_RADIUS_KM:
            out.append(oid)
    return out


_TABLES = None


def _default_tables():
    global _TABLES
    if _TABLES is None:
        _TABLES = load_network_tables()
    return _TABLES


def dist_ids(a: str, b: str) -> list[str]:
    """Ids del registro con los que se puede leer la distancia a–b: directa, inversa y, si faltan, desde el otro
    punto de la misma bahía (muelle ↔ fondeo)."""
    out = [f"net.dist.{a}.{b}.nm", f"net.dist.{b}.{a}.nm"]
    for a2 in [a, *same_bay(a)]:
        for b2 in [b, *same_bay(b)]:
            if (a2, b2) != (a, b):
                out += [f"net.dist.{a2}.{b2}.nm", f"net.dist.{b2}.{a2}.nm"]
    return out
