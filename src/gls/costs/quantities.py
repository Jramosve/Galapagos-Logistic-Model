"""Cantidades de B4: dimensiones físicas para el CapEx y drivers [sim, año] para el OpEx.

Todo sale de los contratos (ServicePlan, Design, OpsResults, DemandCube) y del registro. Lo que todavía no se calcula
devuelve NaN con el id o la clave que falta, nunca un valor por defecto.
"""
from __future__ import annotations

import math

import numpy as np

from gls.config.registry import Registry
from gls.contracts import DemandCube, Design, OpsResults, ServicePlan

NAN = float("nan")


def rget(reg: Registry, pid: str) -> float:
    if pid in reg and reg.param(pid).base is not None:
        return float(reg.get(pid))
    return NAN


# ------------------------------------------------------------------ CapEx: dimensiones físicas
class Sizing:
    """Cantidad de una partida en un emplazamiento. Orden: dato de ingeniería en el registro (`cost.qty.<partida>.<sitio>`
    o `cost.qty.<partida>`), y si no, la fórmula del modelo para su clave. Devuelve (valor, lo que falta)."""

    def __init__(self, reg: Registry, plan: ServicePlan, design: Design):
        self.reg, self.plan, self.design = reg, plan, design

    def __call__(self, item: str, key: str, site: str, node: str) -> tuple[float, str]:
        for pid in (f"cost.qty.{item}.{site}", f"cost.qty.{item}"):
            v = rget(self.reg, pid)
            if not math.isnan(v):
                return v, ""
        if key == "reg":
            return NAN, f"cost.qty.{item}.{site}"
        fn = getattr(self, "_" + key.split(".")[0], None)
        if fn is None:
            return NAN, f"B4 diseño: {key}"
        return fn(key, site, node)

    def _flow_t_day(self, node: str) -> float:
        f = self.plan.node_flows_t.get(node)
        if f is None and self.plan.origin == node:
            f = sum(self.design.design_demand_t_year.values())
        return f / 365 if f is not None else NAN

    def _yard_m2(self, key, site, node):
        ids = ["ops.yard.dwell_days", "ops.yard.peak_factor", "ops.yard.density_t_per_m2", "ops.yard.max_utilization",
               "ops.yard.gross_net"]
        dwell, peak, dens, util, gn = (rget(self.reg, i) for i in ids)
        miss = [i for i, v in zip(ids, (dwell, peak, dens, util, gn)) if math.isnan(v)]
        t_day = self._flow_t_day(node)
        if math.isnan(t_day):
            miss.append(f"flujo de diseño por {node} (B2)")
        if miss:
            return NAN, ", ".join(miss)
        return t_day * dwell * peak / (dens * util) * gn, ""

    def _soft_soil_m2(self, key, site, node):
        from gls.costs.structure import yard_type
        return self._yard_m2(f"yard_m2.{yard_type(self.plan.config)}", site, node)

    def _quay_m(self, key, site, node):
        v = self.design.berth_length_m.get(node, NAN)
        if not math.isnan(v):
            return v, ""
        loa, nb = rget(self.reg, f"cost.design.{site}.loa_m"), rget(self.reg, f"cost.design.{site}.berths")
        k = rget(self.reg, "ops.berth.length_per_loa")
        miss = [i for i, x in ((f"cost.design.{site}.loa_m", loa), (f"cost.design.{site}.berths", nb),
                               ("ops.berth.length_per_loa", k)) if math.isnan(x)]
        return (NAN, ", ".join(miss)) if miss else (loa * k * nb, "")

    def _n(self, key, site, node):
        what = key.split(".", 1)[1]
        if what == "barge":
            opt = self.plan.config.get("flota_transbordo", "")
            ps = self.reg.select(f"net.barge.{opt}.")
            vals = [p.base for p in ps if p.id.endswith(".count") and p.base is not None]
            return (float(sum(vals)), "") if vals else (NAN, f"net.barge.{opt}.<fondeo>.count")
        return NAN, f"B4 diseño: número de {what}"


# ------------------------------------------------------------------ OpEx: drivers [sim, año]
class Drivers:
    """Drivers del OpEx. Las cantidades de B3 son de un año simulado (`ops.year`) por simulación; el resto de años se
    escalan con la demanda de cada simulación (variables y semifijas). La flota y lo fijo no se escalan."""

    def __init__(self, reg: Registry, plan: ServicePlan, ops: OpsResults, demand: DemandCube, years: list[int],
                 op_mask: np.ndarray):
        self.reg, self.plan, self.ops = reg, plan, ops
        t = demand.fields["t"]
        yi = [t.coords["year"].index(y) for y in years]
        ann = np.sum(t.sel(direction="in"), axis=(2, 4))[:, yi, :]          # [sim, año, isla]
        self.islands = t.coords["island"]
        self.D_isl = ann
        self.D = ann.sum(axis=2)                                             # [sim, año]
        self.op = op_mask[None, :]                                           # años de operación
        n = self.D.shape[0]
        self.n = n
        ref_y = ops.year if ops.year in t.coords["year"] else t.coords["year"][0]
        ref = np.sum(t.sel(direction="in")[:, t.coords["year"].index(ref_y)], axis=(1, 2, 3))   # [sim]
        self.scale = self.D / ref[:, None]
        cal = {}
        for r in ops.calibration:
            cal.setdefault(r["sim"], []).append(r)
        self.cal = cal

    def _per_sim(self, f) -> np.ndarray:
        out = np.full(self.n, NAN)
        for s, rows in self.cal.items():
            out[s] = f(rows)
        return out

    def get(self, key: str) -> tuple[np.ndarray | None, str, bool]:
        """(valores [sim, año] o None, lo que falta, ¿se escala con la demanda?)."""
        z = np.zeros_like(self.D)
        if key == "fixed":
            return z + self.op, "", False
        if key in ("dem.t_year", "dem.t_year.islas"):
            return self.D * self.op, "", False
        if key == "ops.vessels":
            v = sum(float(ln.get("fleet", NAN)) for ln in self.ops.lines) if self.ops.lines else NAN
            return (z + v) * self.op, "" if not math.isnan(v) else "flota de B3", False
        if key == "ops.calls":
            return self._per_sim(lambda rr: sum(r["departures"] for r in rr))[:, None] * self.scale * self.op, "", True
        if key == "ops.sea_days":
            v = self.ops.fields["sailing_hours"].values / 24
            return np.asarray(v)[:, None] * self.scale * self.op, "", True
        if key == "ops.port_days":
            isl = np.nansum(self.ops.fields["port_hours"].values, axis=1) / 24
            org = self._per_sim(lambda rr: sum(r["departures"] * (np.nan_to_num(r["load_days"]) + np.nan_to_num(r["wait_origin"]))
                                               for r in rr))
            return (isl + org)[:, None] * self.scale * self.op, "", True
        if key == "ops.transshipments":
            v = np.asarray(self.ops.fields["transshipments"].values)
            return v[:, None] * self.scale * self.op, "", True
        if key == "plan.drayage_teu":
            tpt = rget(self.reg, "net.unit.t_per_teu")
            if math.isnan(tpt):
                return None, "net.unit.t_per_teu", False
            origins = {"caraguay", "storeocean", "gye_terminal_nueva"}
            dray = sum(lg["t_year_base"] for lg in self.plan.legs
                       if lg["mode"] == "terrestre" and lg["from"] == "puertogal" and lg["to"] in ("caraguay", "storeocean"))
            total = sum(lg["t_year_base"] for lg in self.plan.legs if lg["mode"] != "terrestre" and lg["from"] in origins)
            share = dray / total if total else NAN
            return self.D * share / tpt * self.op, "" if total else "flujos de salida por mar (B2)", False
        if key == "plan.t_third_party":
            c = self.plan.config
            if c.get("guayaquil") == "G0":
                share = 1.0
            elif c.get("origen_ruta3") in ("caraguay", "storeocean") and c.get("guayaquil") in ("G1", "G2"):
                r3 = [j for j, i in enumerate(self.islands) if i in ("isabela", "floreana")]
                return self.D_isl[:, :, r3].sum(axis=2) * self.op, "", False
            else:
                share = 0.0
            return self.D * share * self.op, "", False
        if key == "plan.t_hub_santa_cruz":
            if self.plan.config.get("hub", "ninguno") == "ninguno":
                return z, "", False
            j = self.islands.index("santa_cruz")
            return self.D_isl[:, :, j] * self.op, "", False
        if key == "plan.n_barges":
            opt = self.plan.config.get("flota_transbordo", "")
            vals = [p.base for p in self.reg.select(f"net.barge.{opt}.") if p.id.endswith(".count") and p.base is not None]
            return ((z + sum(vals)) * self.op, "", False) if vals else (None, f"net.barge.{opt}.<fondeo>.count", False)
        return None, f"driver de B3/B1 pendiente: {key}", False
