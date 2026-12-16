"""Recepción de carga por tipo en la terminal nueva de PuertoGal (Javi, 16/12/2026).

Regla: la terminal recibe la carga de una escala durante `ops.recv.window_days` días y el buque zarpa al cierre del
último día. Cada tipo de carga entra en sus días: la pesada primero (se estiba al fondo), después la media y general, y
la refrigerada justo antes del zarpe. Los días de cada tipo son parámetros del registro (`ops.recv.<grupo>.first_day`,
`.last_day`); qué categorías de B1 van en cada grupo lo dice `data/inputs/operations/secuencia_carga.csv`.

Convención de días: el día d va de d−1 a d (en días desde que abre la ventana) y la carga de un tipo llega repartida por
igual en sus días. Así:
- espera media en patio de un tipo = ventana − (primer día − 1 + último día) / 2;
- espera media de la escala = media de las esperas ponderada por las toneladas de cada tipo;
- inventario en patio de una escala = lo recibido hasta ese momento, que se vacía en el zarpe; con intervalo entre
  salidas menor que la ventana, se solapan dos escalas y se suman. La punta del ciclo es el máximo de esa curva.

Carga refrigerada: B1 no la separa (va dentro de las categorías de consumo). Mientras falte su cuota
(`ops.recv.reefer.share`, pedida en data_requests.csv) viaja con la carga media; con la cuota se descuenta de la media.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from gls.config.paths import DATA_DIR
from gls.config.registry import Registry

NAN = float("nan")
NEW_TERMINAL = "gye_terminal_nueva"
WINDOW_ID = "ops.recv.window_days"
REEFER_SHARE_ID = "ops.recv.reefer.share"
GROUPS = ("pesada", "media", "reefer")
SEQUENCE = DATA_DIR / "inputs" / "operations" / "secuencia_carga.csv"


def _get(reg: Registry, pid: str) -> float:
    return float(reg.get(pid)) if pid in reg and reg.param(pid).base is not None else NAN


@dataclass
class Group:
    name: str
    label: str
    first_day: float
    last_day: float
    categories: list[str]

    @property
    def days(self) -> float:
        return self.last_day - self.first_day + 1


@dataclass
class ReceptionRule:
    window_days: float
    groups: list[Group]
    reefer_share: float = NAN
    pending: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.pending

    def wait_days(self, g: Group) -> float:
        """Espera media en patio de la carga del grupo, desde que entra hasta el zarpe."""
        return self.window_days - (g.first_day - 1 + g.last_day) / 2

    def shares(self, cat_share: dict[str, float]) -> dict[str, float]:
        """Peso de cada grupo en la carga, con las cuotas por categoría de B1 (suman 1)."""
        tot = sum(v for v in cat_share.values() if v == v)
        s = {g.name: (sum(cat_share.get(c, 0.0) for c in g.categories) / tot if tot else NAN) for g in self.groups}
        rs = self.reefer_share
        if "reefer" in s and rs == rs and "media" in s:
            moved = min(rs, s["media"])
            s["media"] -= moved
            s["reefer"] = s.get("reefer", 0.0) + moved
        return s

    def mean_wait(self, cat_share: dict[str, float]) -> float:
        if not self.ok:
            return NAN
        sh = self.shares(cat_share)
        return float(sum(sh[g.name] * self.wait_days(g) for g in self.groups))

    def inventory(self, t_per_call: float, headway: float, cat_share: dict[str, float], step: float = 0.05) -> pd.DataFrame:
        """Inventario en patio (t) por grupo a lo largo de un ciclo de `headway` días en régimen (escalas solapadas sumadas).
        Columnas: t (días desde que abre la ventana de la escala de referencia) y una por grupo."""
        sh = self.shares(cat_share)
        W = self.window_days
        H = headway if headway == headway and headway > 0 else W
        tt = np.arange(0.0, H, step)
        tt = np.unique(np.concatenate([tt, [(W - 1e-9) % H]]))        # el instante previo al zarpe (la punta)
        out = {"t": tt}
        n_prev = int(math.ceil(W / H))
        for g in self.groups:
            a, b = g.first_day - 1, g.last_day
            q = t_per_call * sh[g.name]

            def one(x):           # recibido de una escala hasta x (x desde que abre su ventana), 0 tras el zarpe
                rec = np.clip((x - a) / max(b - a, 1e-9), 0.0, 1.0) * q
                return np.where((x >= 0) & (x < W), rec, 0.0)

            tot = sum(one(tt + k * H) for k in range(n_prev + 1))
            out[g.name] = tot
        return pd.DataFrame(out)

    def summary(self, t_per_call: float, headway: float, cat_share: dict[str, float]) -> pd.DataFrame:
        """Una fila por grupo: días de recepción, espera media, t por escala y punta en patio (t) del ciclo."""
        sh = self.shares(cat_share)
        inv = self.inventory(t_per_call, headway, cat_share)
        tot = inv[[g.name for g in self.groups]].sum(axis=1)
        i_peak = int(tot.idxmax()) if len(tot) else 0
        rows = [{"group": g.name, "label": g.label, "first_day": g.first_day, "last_day": g.last_day,
                 "wait_days": self.wait_days(g), "share": sh[g.name], "t_per_call": t_per_call * sh[g.name],
                 "t_at_peak": float(inv[g.name].iloc[i_peak]) if len(inv) else NAN} for g in self.groups]
        return pd.DataFrame(rows)

    def peak_t(self, t_per_call: float, headway: float, cat_share: dict[str, float]) -> float:
        inv = self.inventory(t_per_call, headway, cat_share)
        return float(inv[[g.name for g in self.groups]].sum(axis=1).max())


def load_rule(reg: Registry) -> ReceptionRule:
    seq = pd.read_csv(SEQUENCE, dtype=str, keep_default_na=False).set_index("group")
    pending: dict[str, str] = {}
    W = _get(reg, WINDOW_ID)
    if math.isnan(W):
        pending[WINDOW_ID] = "Días de recepción de carga por escala en la terminal nueva"
    groups = []
    for name in GROUPS:
        f, l = _get(reg, f"ops.recv.{name}.first_day"), _get(reg, f"ops.recv.{name}.last_day")
        for pid, v in ((f"ops.recv.{name}.first_day", f), (f"ops.recv.{name}.last_day", l)):
            if math.isnan(v):
                pending[pid] = f"Días de recepción de la carga {name}"
        r = seq.loc[name] if name in seq.index else None
        cats = [c for c in (r["categories"] if r is not None else "").split(";") if c]
        groups.append(Group(name, r["short"] if r is not None else name, f, l, cats))
    for g in groups:
        if not (math.isnan(g.first_day) or math.isnan(g.last_day) or math.isnan(W)):
            if not (1 <= g.first_day <= g.last_day <= W):
                pending[f"ops.recv.{g.name}.first_day"] = (f"Días de la carga {g.name} fuera de la ventana: "
                                                           f"deben cumplir 1 ≤ primero ≤ último ≤ {W:g}")
    return ReceptionRule(W, groups, _get(reg, REEFER_SHARE_ID), pending)


def uses_rule(origin: str) -> bool:
    """La regla se aplica a las líneas que salen de la terminal nueva de PuertoGal (alternativas 3 a 6)."""
    return origin == NEW_TERMINAL


# ------------------------------------------------------------------ consolidación en PuertoGal (Javi, 16/12/2026)
CONSOL_RATE_ID = "ops.consol.t_per_hour"
CONSOL_HOURS_ID = "ops.consol.hours_per_day"
CONSOL_CREWS_ID = "ops.consol.crews"
CONSOL_AUTO_ID = "ops.consol.auto"


@dataclass
class Consolidation:
    """La carga llega suelta a PuertoGal y se consolida en contenedores desde que entra, a `t_per_hour` por cuadrilla
    durante `hours_per_day` horas al día. Con `auto` = 1 el modelo pone las cuadrillas que hacen falta para que la
    consolidación de cada escala acabe antes del zarpe; con 0 se queda con `crews` (las de hoy)."""
    t_per_hour: float
    hours_per_day: float
    crews: float
    auto: bool
    pending: dict[str, str] = field(default_factory=dict)

    @property
    def crew_t_per_day(self) -> float:
        return self.t_per_hour * self.hours_per_day


def load_consolidation(reg: Registry) -> Consolidation:
    vals = {pid: _get(reg, pid) for pid in (CONSOL_RATE_ID, CONSOL_HOURS_ID, CONSOL_CREWS_ID, CONSOL_AUTO_ID)}
    pending = {pid: "Consolidación de la carga en PuertoGal" for pid, v in vals.items() if math.isnan(v)}
    return Consolidation(vals[CONSOL_RATE_ID], vals[CONSOL_HOURS_ID], vals[CONSOL_CREWS_ID],
                         bool(vals[CONSOL_AUTO_ID] == 1), pending)


def arrival_curve(rule: ReceptionRule, cat_share: dict[str, float], x: np.ndarray) -> np.ndarray:
    """Fracción de la carga de una escala recibida en x días desde que abre su ventana (0 → 1)."""
    sh = rule.shares(cat_share)
    out = np.zeros_like(x, dtype=float)
    for g in rule.groups:
        a, b = g.first_day - 1, g.last_day
        out += sh[g.name] * np.clip((x - a) / max(b - a, 1e-9), 0.0, 1.0)
    return out


def required_rate(rule: ReceptionRule, cat_share: dict[str, float], t_per_call: float, headway: float) -> float:
    """t/día de consolidación para acabar cada escala antes del zarpe: máx. sobre s de (carga que entra desde s) /
    (ventana − s), y nunca menos que el ritmo medio de llegada (carga por escala / intervalo)."""
    W = rule.window_days
    s = np.arange(0.0, W, 0.01)
    need = (1 - arrival_curve(rule, cat_share, s)) / (W - s)
    if not (t_per_call == t_per_call and headway == headway and headway > 0):
        return NAN
    return float(max(need.max() * t_per_call, t_per_call / headway))


def consolidation_delay(rule: ReceptionRule, cat_share: dict[str, float], t_per_call: float, headway: float,
                        rate_t_per_day: float, cycles: int = 40, dt: float = 0.02) -> float:
    """Días que la consolidación de una escala acaba después del cierre de la ventana, en régimen (fluido: la carga
    se consolida por orden de llegada a `rate_t_per_day`; lo que no da tiempo pasa a la escala siguiente). Infinito si
    la carga media que llega supera la capacidad (la cola crece sin límite)."""
    if not (t_per_call == t_per_call and rate_t_per_day == rate_t_per_day and headway == headway and headway > 0):
        return NAN
    if t_per_call / headway >= rate_t_per_day * (1 - 1e-9):
        return float("inf")
    W = rule.window_days
    t = np.arange(0.0, cycles * headway + W, dt)
    A = sum(t_per_call * arrival_curve(rule, cat_share, t - k * headway) for k in range(cycles))   # llegadas acumuladas
    D = np.empty_like(A)                                                                           # consolidado acumulado
    done = 0.0
    for n, a in enumerate(A):
        done = min(a, done + rate_t_per_day * dt) if n else 0.0
        D[n] = done
    k = cycles - 2                                                         # una escala en régimen
    target = (k + 1) * t_per_call
    finish = t[np.searchsorted(D, target - 1e-6)] - k * headway
    return max(0.0, float(finish - W))
