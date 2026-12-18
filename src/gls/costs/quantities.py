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

    def __init__(self, reg: Registry, plan: ServicePlan, design: Design, ops: OpsResults | None = None):
        self.reg, self.plan, self.design, self.ops = reg, plan, design, ops

    def __call__(self, item: str, key: str, site: str, node: str) -> tuple[float, str]:
        for pid in (f"cost.qty.{item}.{site}", f"cost.qty.{item}"):
            v = rget(self.reg, pid)
            if not math.isnan(v):
                return v, ""
        if key == "reg":
            return NAN, f"cost.qty.{item}.{site}"
        if key.startswith("ratio_"):
            return self._ratio(key, site, node)
        fn = getattr(self, "_" + key.split(".")[0], None)
        if fn is None:
            return NAN, f"B4 diseño: {key}"
        return fn(key, site, node)

    def _flow_t_day(self, node: str) -> float:
        f = self.plan.node_flows_t.get(node)
        if f is None and self.plan.origin == node:
            f = sum(self.design.design_demand_t_year.values())
        return f / 365 if f is not None else NAN

    def _yard_peak_t(self, node: str) -> float:
        """Toneladas en el patio de la terminal nueva en la punta del ciclo con la demanda de diseño, según la regla de
        recepción por tipo de carga que aplica B3 (`OpsResults.extras["reception_lines"]`); las líneas que salen del mismo
        nodo se suman. NaN si B3 no la ha calculado para este nodo."""
        lines = [ln for ln in ((self.ops.extras.get("reception_lines") if self.ops is not None else None) or [])
                 if ln.get("origin") == node]
        return float(sum(ln["peak_design_t"] for ln in lines)) if lines else NAN

    def _yard_m2(self, key, site, node):
        """Superficie del patio. En la terminal nueva: punta del ciclo de B3 (regla de recepción) × factor punta / (densidad
        × utilización) × bruto/neto. En el resto: t/día × permanencia × factor punta / (densidad × utilización) × bruto/neto."""
        peak_t = self._yard_peak_t(node)
        if not math.isnan(peak_t):
            ids = ["ops.yard.peak_factor", "ops.yard.density_t_per_m2", "ops.yard.max_utilization", "ops.yard.gross_net"]
            peak, dens, util, gn = (rget(self.reg, i) for i in ids)
            miss = [i for i, v in zip(ids, (peak, dens, util, gn)) if math.isnan(v)]
            return (NAN, ", ".join(miss)) if miss else (peak_t * peak / (dens * util) * gn, "")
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

    SITE_KIND = {"gye_nueva": "origen", "hub": "hub", "sc": "isla", "sz": "isla", "canal": "isla"}

    def _berths(self, key, site, node):
        for pid in (f"cost.design.{site}.berths", f"cost.design.berths.{self.SITE_KIND.get(site, 'isla')}"):
            v = rget(self.reg, pid)
            if not math.isnan(v):
                return v, ""
        if not math.isnan(self.design.n_berths.get(node, NAN)):
            return self.design.n_berths[node], ""
        return NAN, f"cost.design.berths.{self.SITE_KIND.get(site, 'isla')}"

    def _quay_m(self, key, site, node):
        v = self.design.berth_length_m.get(node, NAN)
        if not math.isnan(v):
            return v, ""
        vt = self.plan.config.get("buque_principal", "")
        loa_ids = [f"cost.design.{site}.loa_m", f"net.vessel.{vt}.loa_m"]
        loa = next((rget(self.reg, i) for i in loa_ids if not math.isnan(rget(self.reg, i))), NAN)
        if math.isnan(loa):
            loa = self._scaled_loa(vt)
        nb, why = self._berths("berths", site, node)
        k = rget(self.reg, "ops.berth.length_per_loa")
        miss = [m for m in (loa_ids[1] if math.isnan(loa) else "", why, "ops.berth.length_per_loa" if math.isnan(k) else "") if m]
        return (NAN, ", ".join(miss)) if miss else (loa * k * nb, "")

    def _scaled_loa(self, vt: str) -> float:
        """Eslora de un buque que dimensiona el modelo (sin eslora en el registro): semejanza geométrica con el buque
        multipropósito de hoy, eslora = eslora_ref × (capacidad / capacidad_ref) ^ `cost.design.loa_scale_exponent`."""
        cap, k = rget(self.reg, f"net.vessel.{vt}.capacity_t"), rget(self.reg, "cost.design.loa_scale_exponent")
        ref_l, ref_c = rget(self.reg, "net.vessel.multiproposito.loa_m"), rget(self.reg, "net.vessel.multiproposito.capacity_t")
        if any(math.isnan(x) for x in (cap, k, ref_l, ref_c)) or cap <= 0 or ref_c <= 0:
            return NAN
        return ref_l * (cap / ref_c) ** k

    def _one(self, key, site, node):
        return 1.0, ""

    def _gate_lanes(self, key, site, node):
        r, t = rget(self.reg, "cost.ratio.gate_tday_per_lane"), self._flow_t_day(node)
        miss = [m for m, v in (("cost.ratio.gate_tday_per_lane", r), (f"flujo de diseño por {node} (B2)", t)) if math.isnan(v)]
        return (NAN, ", ".join(miss)) if miss else (float(max(1, math.ceil(t / r))), "")

    def _perimeter_m(self, key, site, node):
        from gls.costs.structure import yard_type
        y, why = self._yard_m2(f"yard_m2.{yard_type(self.plan.config)}", site, node)
        k = rget(self.reg, "cost.ratio.site_area_per_yard")
        miss = [m for m in (why, "cost.ratio.site_area_per_yard" if math.isnan(k) else "") if m]
        return (NAN, ", ".join(miss)) if miss else (4 * math.sqrt(y * k), "")

    def _ratio(self, key, site, node):
        """Cantidades por ratio: `ratio_tday` (por t/día de diseño del emplazamiento), `ratio_tday_n` (lo mismo, en unidades
        enteras con mínimo 1), `ratio_site` (por emplazamiento), `ratio_berth` (por atraque), `ratio_barge` (por gabarra)."""
        kind, name = key.split(":", 1)
        rid = f"cost.ratio.{name}"
        r = rget(self.reg, rid)
        if kind in ("ratio_tday", "ratio_tday_n"):
            base, why = self._flow_t_day(node), "" if not math.isnan(self._flow_t_day(node)) else f"flujo de diseño por {node} (B2)"
        elif kind == "ratio_site":
            base, why = 1.0, ""
        elif kind == "ratio_berth":
            base, why = self._berths("berths", site, node)
        else:
            base, why = self._n("n.barge", site, node)
        miss = [m for m in (why, rid if math.isnan(r) else "") if m]
        if miss:
            return NAN, ", ".join(miss)
        q = base * r
        return (float(max(1, math.ceil(q - 1e-9))) if kind in ("ratio_tday_n", "ratio_barge") else q), ""

    def _annual_moves(self, node: str) -> tuple[float, str]:
        from gls.costs.structure import yard_type
        t_day = self._flow_t_day(node)
        ytype = yard_type(self.plan.config)
        tid = "net.unit.t_per_container" if ytype == "contenedores" else f"ops.equip.t_per_move.{ytype}"
        tpm = rget(self.reg, tid)
        miss = [x for x, v in ((tid, tpm), (f"flujo de diseño por {node} (B2)", t_day)) if math.isnan(v)]
        return (NAN, ", ".join(miss)) if miss else (t_day * 365 / tpm, "")

    def _equipment(self, node: str, prod_id: str, per_unit_id: str | None = None) -> tuple[float, str]:
        """Equipos = movimientos anuales × factor punta × movimientos por unidad / (productividad × horas al año × utilización)."""
        moves, why = self._annual_moves(node)
        ids = [prod_id, "ops.equip.hours_per_year", "ops.equip.max_utilization", "ops.yard.peak_factor"] + ([per_unit_id] if per_unit_id else [])
        vals = [rget(self.reg, i) for i in ids]
        miss = [i for i, v in zip(ids, vals) if math.isnan(v)] + ([why] if why else [])
        if miss:
            return NAN, ", ".join(miss)
        prod, hours, util, peak = vals[:4]
        per = vals[4] if per_unit_id else 1.0
        return float(max(1, math.ceil(moves * peak * per / (prod * hours * util)))), ""

    def _n(self, key, site, node):
        what = key.split(".", 1)[1]
        if what == "mobile_crane":
            return self._equipment(node, "ops.equip.mhc.moves_per_h")
        if what == "reach_stacker":
            return self._equipment(node, "ops.equip.rs.moves_per_h", "ops.equip.rs.moves_per_unit")
        if what == "fender":
            q, why = self._quay_m("quay_m", site, node)
            sp = rget(self.reg, "cost.design.fender_spacing_m")
            miss = ", ".join(x for x in (why, "cost.design.fender_spacing_m" if math.isnan(sp) else "") if x)
            return (NAN, miss) if miss else (math.ceil(q / sp) + 1, "")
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
        if key == "dem.t_waste":                 # residuos de retorno = t de entrada × coeficiente (hasta tener los de B1)
            k = rget(self.reg, "cost.ratio.waste_t_per_t_in")
            return (None, "cost.ratio.waste_t_per_t_in", False) if math.isnan(k) else (self.D * k * self.op, "", False)
        if key == "ops.vessels":
            v = sum(float(ln.get("fleet", NAN)) for ln in self.ops.lines) if self.ops.lines else NAN
            return (z + v) * self.op, "" if not math.isnan(v) else "flota de B3", False
        if key == "ops.calls":
            return self._per_sim(lambda rr: sum(r["departures"] for r in rr))[:, None] * self.scale * self.op, "", True
        if key in ("ops.fuel_sea_t", "ops.fuel_port_t"):     # combustible de B3, buque a buque (Javi 17/12/2026)
            v = self.ops.extras.get(key.replace("ops.", ""))
            if v is None:
                return None, "combustible de B3", False
            return np.asarray(v)[:, None] * self.scale * self.op, "", True
        if key == "ops.sea_days":
            v = self.ops.fields["sailing_hours"].values / 24
            return np.asarray(v)[:, None] * self.scale * self.op, "", True
        if key == "ops.port_days":            # cada escala una vez (auditoría 16/12/2026), con carga y espera en origen
            v = self.ops.extras.get("vessel_port_days")
            if v is None:
                return None, "días en puerto de B3", False
            return np.asarray(v)[:, None] * self.scale * self.op, "", True
        if key == "ops.transshipments":
            v = np.asarray(self.ops.fields["transshipments"].values)
            return v[:, None] * self.scale * self.op, "", True
        if key == "plan.drayage_teu":
            tpt = rget(self.reg, "net.unit.t_per_teu")
            if math.isnan(tpt):
                return None, "net.unit.t_per_teu", False
            origins = {"caraguay", "gye_terminal_nueva"}
            dray = sum(lg["t_year_base"] for lg in self.plan.legs
                       if lg["mode"] == "terrestre" and lg["from"] == "puertogal" and lg["to"] == "caraguay")
            total = sum(lg["t_year_base"] for lg in self.plan.legs if lg["mode"] != "terrestre" and lg["from"] in origins)
            share = dray / total if total else NAN
            return self.D * share / tpt * self.op, "" if total else "flujos de salida por mar (B2)", False
        if key == "plan.t_third_party":
            c = self.plan.config
            if c.get("guayaquil") == "G0":
                share = 1.0
            elif c.get("origen_ruta3") == "caraguay" and c.get("guayaquil") in ("G1", "G2"):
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
        if key == "plan.t_feeder":                 # carga que el feeder lleva desde el hub (Baltra o San Cristóbal)
            if not any(lg["mode"] == "maritimo_feeder" for lg in self.plan.legs):
                return z, "", False
            feeder_links = {lg["link"] for lg in self.plan.legs if lg["mode"] == "maritimo_feeder"}
            fj = [j for j, i in enumerate(self.islands) if feeder_links & set(self.plan.routes.get(i, []))]
            return self.D_isl[:, :, fj].sum(axis=2) * self.op, "", False
        if key == "plan.n_barges":
            opt = self.plan.config.get("flota_transbordo", "")
            vals = [p.base for p in self.reg.select(f"net.barge.{opt}.") if p.id.endswith(".count") and p.base is not None]
            return ((z + sum(vals)) * self.op, "", False) if vals else (None, f"net.barge.{opt}.<fondeo>.count", False)
        if key == "ops.origin_berth_m_days":
            c = self.plan.config
            third = {"principal": c.get("guayaquil") == "G0",
                     "ruta3": c.get("guayaquil") == "G0" or c.get("origen_ruta3") == "caraguay"}
            types = {ln["role"]: ln["type"] for ln in self.ops.lines}
            miss = []
            def f(rows):
                tot = 0.0
                for r in rows:
                    if not third.get(r["line"], False):
                        continue
                    loa = rget(self.reg, f"net.vessel.{types.get(r['line'])}.loa_m")
                    if math.isnan(loa):
                        miss.append(f"net.vessel.{types.get(r['line'])}.loa_m")
                    tot += r["departures"] * (np.nan_to_num(r["load_days"]) + np.nan_to_num(r["wait_origin"])) * loa
                return tot
            v = self._per_sim(f)
            return v[:, None] * self.scale * self.op, ", ".join(sorted(set(miss))), True
        if key in ("vessel_value", "barge_value"):
            if key == "barge_value":
                opt = self.plan.config.get("flota_transbordo", "")
                vals = [p.base for p in self.reg.select(f"net.barge.{opt}.") if p.id.endswith(".count") and p.base is not None]
                vid = "cost.vessel_value.gabarra"
                val = rget(self.reg, vid)
                n_ = float(sum(vals)) if vals else NAN
            else:
                miss, n_, val = [], 0.0, 0.0
                for ln in self.ops.lines:
                    vid = f"cost.vessel_value.{ln['type']}"
                    x = rget(self.reg, vid)
                    if math.isnan(x):
                        miss.append(vid)
                    n_ += float(ln.get("fleet", NAN))
                    val += float(ln.get("fleet", NAN)) * x
                if not self.ops.lines:
                    return None, "flota de B3", False
                return (np.zeros_like(self.D) + val) * self.op, ", ".join(miss), False
            return (np.zeros_like(self.D) + n_ * val) * self.op, vid if math.isnan(val) else "", False
        return None, f"driver de B3/B1 pendiente: {key}", False
