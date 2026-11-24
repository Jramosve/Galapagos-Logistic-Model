"""Tests de B3 (SimPy): calibración del comparador, propagación de NaN y contrato."""
import math

import numpy as np
import pandas as pd
import pytest

from gls import network, operations
from gls.config.scenario import load_scenario
from gls.orchestrator import annual_inbound_by_island, run_demand, size_design


@pytest.fixture(scope="module")
def setup():
    sc = load_scenario("base")
    sc.simulation.n_sims = 40
    reg = sc.resolved_registry()
    d = run_demand(sc, reg)
    base = dict(zip(d.fields["t"].coords["island"], np.nanmean(annual_inbound_by_island(d)[:, 0, :], axis=0)))
    def go(alt):
        des = size_design(reg, d, alt, 90)
        plan = network.run(reg, alt, 0, base, des.design_demand_t_year)
        return plan, operations.run(reg, plan, des, d)
    return reg, d, go


def test_comparator_reproduces_itinerary(setup):
    reg, d, go = setup
    plan, ops = go("A")
    assert ops.validate() == [] and not ops.stub
    c = pd.DataFrame(ops.calibration).groupby("line").mean(numeric_only=True)
    assert c.loc["principal", "departures"] == pytest.approx(365 / reg.get("ops.sched.principal.caraguay.G0.headway_days"), abs=1.5)
    assert c.loc["principal", "headway"] == pytest.approx(reg.get("ops.itin.r12.headway"), rel=0.05)
    assert c.loc["principal", "rotation"] == pytest.approx(reg.get("ops.itin.r12.rotation"), rel=0.10)
    assert c.loc["principal", "stay_sc_fondeo"] == pytest.approx(reg.get("ops.itin.r12.sc_stay"), rel=0.10)
    assert c.loc["principal", "cv_t_per_call"] == pytest.approx(reg.get("ops.sptmf.r12.payload_cv"), abs=0.08)


def test_ruta3_order_follows_itinerary(setup):
    _, _, go = setup
    _, ops = go("A")
    r3 = next(ln for ln in ops.lines if ln["role"] == "ruta3")
    assert r3["patterns"][0]["stops"] == ["floreana_fondeo", "isabela_fondeo"]


def test_outputs_and_unknowns(setup):
    _, d, go = setup
    _, ops = go("A")
    F = ops.fields
    assert np.isfinite(F["e2e_days"].values).all() and (F["e2e_days"].values > 0).all()
    assert (ops.extras["e2e_max_days"] >= F["e2e_days"].values).all()
    assert np.isnan(F["fuel_t"].values).all() and np.isnan(F["abg_queue_hours"].values).all()   # sin parámetros: NaN, no cero
    assert ((F["p_gap_gt_autonomy"].values >= 0) & (F["p_gap_gt_autonomy"].values <= 1)).all()
    assert ops.trace and {"Espera en Guayaquil", "Carga en Guayaquil"} <= {t["stage"] for t in ops.trace}


def test_pending_alternative_is_nan(setup):
    _, _, go = setup
    _, ops = go("B")
    assert ops.validate() == []
    assert np.isnan(ops.fields["e2e_days"].values).all()
    assert any("pendientes" in n for n in ops.notes) and ops.pending


def test_more_frequency_less_e2e(setup):
    """Con un intervalo menor (más zarpes), el extremo a extremo medio baja."""
    reg, d, go = setup
    plan, ops13 = go("A3")
    reg2 = reg.with_overrides({"ops.sched.principal.caraguay.G0.headway_days": 10.0, "ops.sched.principal.caraguay.G0.fleet": 3})
    des = size_design(reg2, d, "A3", 90)
    ops10 = operations.run(reg2, plan, des, d)
    assert np.nanmean(ops10.fields["e2e_days"].values[:, :2]) < np.nanmean(ops13.fields["e2e_days"].values[:, :2])
