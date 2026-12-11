import re
from pathlib import Path

import pytest

from gls.checks import Status, registry_checks
from gls.config import load_registry

from .conftest import edit_registry

SRC = Path(__file__).resolve().parents[1] / "src"


def by_name(results):
    return {r.check: r for r in results}


def test_base_registry_passes_all_checks():
    res = registry_checks.run(load_registry())
    assert not [r for r in res if r.status is Status.FAIL], [r for r in res if r.failed]


def test_datos_de_partida_loaded():
    reg = load_registry()
    assert reg.get("dem.pop.res.total") == 30265
    assert reg.get("dem.visitors.total.2025") == 290404
    islands = ["santa_cruz", "san_cristobal", "isabela", "floreana"]
    assert reg.get("dem.cargo.in.2025.total") == 87563
    assert sum(reg.get(f"dem.cargo.island.share.{i}") for i in islands) == pytest.approx(1.0)
    assert all(reg.param(f"dem.cargo.island.share.{i}").status == "estimado" for i in islands)  # SPTMF redondeado (23/11/2026)
    # Las cifras 2025 de la propuesta no se marcan como verificadas.
    assert reg.param("dem.cargo.in.2025.total").status == "verificado"  # dato oficial SPTMF
    # La cifra OIM de 77.000 t es una proyección 2025, no un dato 2021.
    assert "dem.cargo.in.2021.total_oim" not in reg
    assert reg.param("dem.cargo.in.oim_proj.2025").status == "estimado"


def test_missing_source_fails(registry_copy):
    edit_registry(registry_copy, "dem.visitors.total.2025", source="")
    r = by_name(registry_checks.run(load_registry(registry_copy)))["registro.fuente_estado_gobierno"]
    assert r.status is Status.FAIL and any("sin source" in i for i in r.items)


def test_missing_status_fails(registry_copy):
    edit_registry(registry_copy, "dem.pop.res.total", status="")
    r = by_name(registry_checks.run(load_registry(registry_copy)))["registro.fuente_estado_gobierno"]
    assert r.status is Status.FAIL


def test_invalid_status_fails(registry_copy):
    edit_registry(registry_copy, "dem.pop.res.total", status="probable")
    assert by_name(registry_checks.run(load_registry(registry_copy)))["registro.fuente_estado_gobierno"].failed


def test_shares_must_sum_to_one(registry_copy):
    edit_registry(registry_copy, "dem.pop.res.share.isabela", base="0.15")
    assert by_name(registry_checks.run(load_registry(registry_copy)))["4b.repartos_suman_1"].failed


def test_island_shares_must_sum_to_one(registry_copy):
    edit_registry(registry_copy, "dem.cargo.island.share.isabela", base="0.2")
    assert by_name(registry_checks.run(load_registry(registry_copy)))["4b.repartos_suman_1"].failed


def test_range_order(registry_copy):
    edit_registry(registry_copy, "dem.pop.res.floreana", base="200")
    assert by_name(registry_checks.run(load_registry(registry_copy)))["registro.valores_y_rangos"].failed


def test_triangular_needs_range(registry_copy):
    edit_registry(registry_copy, "ops.res.disruption.rate", distribution="triangular")
    assert by_name(registry_checks.run(load_registry(registry_copy)))["registro.valores_y_rangos"].failed


def test_unknown_unit_fails(registry_copy):
    edit_registry(registry_copy, "dem.pop.res.total", unit="people")
    assert by_name(registry_checks.run(load_registry(registry_copy)))["4c.unidades_registro"].failed


def test_module_prefix_mismatch_fails(registry_copy):
    edit_registry(registry_copy, "dem.pop.res.total", module="finance")
    assert by_name(registry_checks.run(load_registry(registry_copy)))["registro.vocabulario"].failed


def test_estimate_without_method_warns(registry_copy):
    edit_registry(registry_copy, "dem.pop.res.total", method="")
    assert by_name(registry_checks.run(load_registry(registry_copy)))["registro.metodo_estimados"].status is Status.WARN


def test_missing_tolerance_fails_cleanly(registry_copy):
    edit_registry(registry_copy, "chk.tol.shares", id="chk.tol.renamed")
    res = registry_checks.run(load_registry(registry_copy))
    assert any(r.failed and "chk.tol.shares" in r.message for r in res)


def test_param_ids_used_in_src_exist_in_registry():
    """Todo id de parámetro citado en src/ existe en el registro (o es opcional y se trata como SKIP)."""
    from gls.config import load_scenario

    reg = load_scenario("base").base_registry()  # CSV + libro de demanda
    # Opcionales: su ausencia desactiva una capa o da SKIP/advertencia.
    optional = {"fin.dscr.covenant", "dem.pop.temp.total", "dem.mc.dirichlet.alpha_mix",
                "dem.mc.dirichlet.alpha_island", "dem.mc.bootstrap.block_months", "dem.growth.intensity",
                "dem.mc.bootstrap.exclude_from", "dem.mc.bootstrap.exclude_to",
                "dem.cargo.in.2019.total_sptmf", 
                "dem.growth.residents", "dem.growth.visitors", "dem.int.gdp.slope", "dem.int.gdp.intercept", "dem.int.gdp.sigma", "dem.int.gdp.sigma_level", "dem.int.sigma_level", "dem.mc.noise_rho", "dem.mc.noise_ramp_years",
                "dem.vis.noise_sd", "dem.vis.target_growth", "dem.vis.target_until",
                "ops.offshore.work_hours_per_day", "net.unit.t_per_teu", "net.unit.t_per_container", "net.itinerary.multistop_share",
                # datos de diseño de las gabarras nuevas: llegan con la hoja docs/datos_diseno_opciones.xlsx (design_data)
                "net.barge.gabarras_nuevas.capacity_containers", "ops.barge.gabarras_nuevas.cycle_hours",
                # B4: parámetros pedidos en docs/b4_costes_unitarios.xlsx (NaN y línea pendiente mientras falten)
                "ops.fuel.port_t_per_day", "ops.fuel.sea_t_per_day", "ops.yard.density_t_per_m2", "ops.yard.dwell_days",
                "ops.yard.gross_net", "ops.yard.max_utilization", "ops.yard.peak_factor",
                # B4: claves de drivers (no son ids del registro)
                "cost.qty", "dem.t_year", "dem.t_year.islas", "ops.calls", "ops.port_days", "ops.sea_days",
                "ops.transshipments", "ops.vessels"}  # B2: pendiente; se lee con Lookup y da NaN (data_requests)  # alternativas: senda/dem.vis.* o tasa constante
    from gls.config.sources.cost_inputs import DESIGN, PRIORITY
    optional |= {d[0] for d in DESIGN} | PRIORITY         # B4: pedidos en docs/b4_costes_unitarios.xlsx
    optional |= {"ops.equip.rs.moves_per_unit", "ops.equip.hours_per_year", "ops.equip.max_utilization", "ops.origin_berth_m_days"}
    pattern = re.compile(r"""["']((?:dem|net|ops|cost|fin|imp|chk|gov)\.[a-z0-9_.]+)["']""")
    used = {m for f in SRC.rglob("*.py") for m in pattern.findall(f.read_text(encoding="utf-8"))}
    used = {u for u in used if not u.endswith(".")}  # prefijos de vocabulario
    ids = [p.id for p in reg.params]
    is_prefix = lambda u: any(i.startswith(u + ".") for i in ids)
    missing = sorted(u for u in used - optional if u not in reg and not is_prefix(u))
    assert not missing, missing


def test_missing_editable_by_fails(registry_copy):
    edit_registry(registry_copy, "dem.pop.res.total", editable_by="")
    r = by_name(registry_checks.run(load_registry(registry_copy)))["registro.fuente_estado_gobierno"]
    assert r.failed and any("editable_by" in i for i in r.items)


def test_capex_method_only_in_costs(registry_copy):
    edit_registry(registry_copy, "dem.pop.res.total", capex_method="fijo")
    assert by_name(registry_checks.run(load_registry(registry_copy)))["registro.fuente_estado_gobierno"].failed


def test_mix2019_normalised():
    reg = load_registry()
    mix = {p.category: p.base for p in reg.select("dem.cargo.mix2019.share.")}
    assert sum(mix.values()) == pytest.approx(1.0, abs=1e-9)
    assert mix["cemento"] == pytest.approx(24 / 101, abs=1e-4)
