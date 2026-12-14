"""B1: motor de Monte Carlo, libro de parámetros y calibración.

Todos los valores de estos tests son SINTÉTICOS (solo para probar el mecanismo).
"""
import numpy as np
import pandas as pd
import pytest
import yaml

from gls.checks import Status, has_failures, run_all
from gls.config import load_categories, load_scenario
from gls.config.demand_workbook import WORKBOOK_PATH
from gls.config.history import load_history
from gls.demand import calibrate
from gls.evaluation.demand_report import fans
from gls.orchestrator import annual_inbound_by_island, run_demand

CATS = list(load_categories())
META = dict(source="SINTÉTICO (test)", year=2026, status="supuesto", editable_by="cliente")


NEUTRAL = {}


@pytest.fixture(autouse=True)
def _neutral(neutral_wb):
    NEUTRAL["path"] = neutral_wb


def make_wb(tmp_path, edits: dict) -> str:
    sheets = pd.read_excel(NEUTRAL["path"], sheet_name=None, dtype=object)
    for name, fn in edits.items():
        sheets[name] = fn(sheets[name].copy())
    p = tmp_path / "wb.xlsx"
    with pd.ExcelWriter(p, engine="openpyxl") as xw:
        for n, df in sheets.items():
            df.to_excel(xw, sheet_name=n, index=False)
    return str(p)


def make_sc(tmp_path, n=200, **changes):
    data = yaml.safe_load((WORKBOOK_PATH.parents[1] / "scenarios" / "base.yaml").read_text(encoding="utf-8"))
    data["simulation"]["n_sims"] = n
    data["demand_workbook"] = str(NEUTRAL["path"])
    data["demand_history"] = None
    data.update(intensity_driver="fixed", driver_mode="por_categoria", tourism_scenario="organico",
                policy_regime="actual")
    data.update(changes)
    p = tmp_path / "sc.yaml"
    p.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return load_scenario(p)


def set_param(pid, **vals):
    def fn(df):
        mask = df["id"] == pid
        if not mask.any():
            df = pd.concat([df, pd.DataFrame([{"id": pid, "unit": "ratio", "island": "all", "category": "all",
                                               "distribution": "fixed", **META}])], ignore_index=True)
            mask = df["id"] == pid
        for k, v in {**META, **vals}.items():
            df.loc[mask, k] = v
        return df
    return fn


def chain(*fns):
    def f(df):
        for g in fns:
            df = g(df)
        return df
    return f


def totals(d):
    return annual_inbound_by_island(d).sum(axis=2)  # [sim, year]


def test_base_is_flat_and_calibrated(tmp_path):
    d = run_demand(make_sc(tmp_path, n=20))
    tot = totals(d)
    assert tot == pytest.approx(87563, rel=1e-5)
    assert not d.stub


def test_growth_uncertainty(tmp_path):
    wb = make_wb(tmp_path, {"parametros": set_param("dem.growth.residents", base=0.02, low=0.0, high=0.04,
                                                     distribution="triangular")})
    d = run_demand(make_sc(tmp_path, demand_workbook=wb))
    tot = totals(d)
    assert tot[:, 0] == pytest.approx(87563, rel=1e-5)          # año base calibrado
    assert tot[:, -1].std() > 0 and tot[:, -1].mean() > 87563
    # construcción no depende de la población
    cem = d.fields["t"].sel(direction="in", category="cemento")
    assert np.allclose(cem[:, -1].sum(axis=(1, 2)), cem[:, 0].sum(axis=(1, 2)))


def test_visitor_cap_regime(tmp_path):
    grow = set_param("dem.growth.visitors", base=0.05)
    cap = lambda df: pd.DataFrame([{"id": "actual", "probability": 0.5, **META},
                                   {"id": "techo", "probability": 0.5, "visitor_cap": 300000, "start_year": 2027, **META}])
    wb = make_wb(tmp_path, {"parametros": grow, "regimenes": cap})
    free = run_demand(make_sc(tmp_path, n=50, demand_workbook=wb, policy_regime="actual"))
    capped = run_demand(make_sc(tmp_path, n=50, demand_workbook=wb, policy_regime="techo"))
    mixed = run_demand(make_sc(tmp_path, n=200, demand_workbook=wb, policy_regime="aleatorio"))
    assert totals(capped)[:, -1].mean() < totals(free)[:, -1].mean()
    assert {"actual", "techo"} == set(mixed.regimes)


def test_events_reduce_demand(tmp_path):
    ev = lambda df: pd.DataFrame([{"id": "choque", "group": "visitantes", "rate_per_year": 0.5, "duration_months": 12,
                                   "impact": -0.6, **META}])
    wb = make_wb(tmp_path, {"eventos": ev})
    d = run_demand(make_sc(tmp_path, demand_workbook=wb))
    tot = totals(d)
    assert tot[:, 0] == pytest.approx(87563, rel=1e-5)          # eventos desde el año siguiente al base
    assert tot[:, 1:].mean() < 87563 and tot[:, -1].min() < 87563


def test_dirichlet_and_calibration_check(tmp_path):
    p = chain(set_param("dem.mc.dirichlet.alpha_mix", base=200), set_param("dem.mc.dirichlet.alpha_island", base=300))
    wb = make_wb(tmp_path, {"parametros": p})
    sc = make_sc(tmp_path, n=300, demand_workbook=wb)
    d = run_demand(sc)
    viv = d.fields["t"].sel(direction="in", category="viveres")[:, 0].sum(axis=(1, 2))
    assert viv.std() > 0
    res = run_all(sc)
    assert next(r for r in res if r.check.startswith("5.")).status is Status.PASS


def test_seasonality_outputs_and_density(tmp_path):
    prof = [1.0] * 11 + [1.35]
    est = lambda df: df.assign(**{f"m{m:02d}": prof[m - 1] for m in range(1, 13)}, **META)
    cat = lambda df: df.assign(density_t_m3=0.5, out_coef=0.1, **META)
    wb = make_wb(tmp_path, {"estacionalidad": est, "categorias": cat})
    d = run_demand(make_sc(tmp_path, n=10, demand_workbook=wb))
    t, m3 = d.fields["t"], d.fields["m3"]
    mon = t.sel(direction="in")[0, 0].sum(axis=(1, 2))
    assert mon[11] / mon.mean() == pytest.approx(1.35 / np.mean(prof), rel=1e-5)
    assert np.allclose(t.sel(direction="out"), 0.1 * t.sel(direction="in"))
    assert np.allclose(m3.values, t.values / 0.5)
    f = fans(d, [10, 50, 90])
    assert {"entradas_total", "salidas_total", "factor_punta_mensual"} <= set(f)


def test_partial_season_row_fails(tmp_path):
    est = lambda df: df.assign(m01=1.2)
    wb = make_wb(tmp_path, {"estacionalidad": est})
    res = run_all(make_sc(tmp_path, n=10, demand_workbook=wb), execute_chain=False)
    assert next(r for r in res if r.check == "demanda.libro_formato").failed


def test_missing_source_in_workbook_fails(tmp_path):
    wb = make_wb(tmp_path, {"parametros": set_param("dem.growth.agro", base=0.01, source=None)})
    assert has_failures(run_all(make_sc(tmp_path, n=10, demand_workbook=wb), execute_chain=False))


def test_unknown_regime_fails(tmp_path):
    res = run_all(make_sc(tmp_path, n=10, policy_regime="no_existe"), execute_chain=False)
    assert next(r for r in res if r.check == "demanda.regimen").failed


# --------------------------------------------------------------------------- históricos
def synthetic_history(years=(2021, 2022, 2023, 2024), seed=0):
    rng = np.random.default_rng(seed)
    prof = np.array([0.9, 0.85, 0.9, 0.95, 1.0, 1.0, 1.05, 1.0, 0.8, 1.0, 1.15, 1.4])
    split = {"santa_cruz": 0.6, "san_cristobal": 0.3, "isabela": 0.09, "floreana": 0.01}
    rows = []
    for y in years:
        for m in range(1, 13):
            for c in CATS:
                for i, s in split.items():
                    rows.append(dict(year=y, month=m, island=i, category=c,
                                     t=1000 * s * prof[m - 1] * rng.lognormal(0, 0.05), weight_basis="bruto",
                                     source="SINTÉTICO"))
    return pd.DataFrame(rows)


def test_calibration_recovers_profile_and_split():
    cal = calibrate(synthetic_history(), CATS)
    assert cal.years == [2021, 2022, 2023, 2024]
    assert cal.season.loc["viveres", "m12"] == pytest.approx(1.4 / np.mean([0.9, 0.85, 0.9, 0.95, 1.0, 1.0, 1.05, 1.0, 0.8, 1.0, 1.15, 1.4]), rel=0.05)
    assert cal.island_split.loc["cemento", "santa_cruz"] == pytest.approx(0.6, rel=0.05)
    assert cal.alpha_mix is not None and cal.alpha_mix > 0
    assert cal.residuals.shape == (48, len(CATS))


def test_bootstrap_with_history(tmp_path):
    h = tmp_path / "hist.xlsx"
    with pd.ExcelWriter(h, engine="openpyxl") as xw:
        synthetic_history().to_excel(xw, sheet_name="carga", index=False)
    df, issues = load_history(h)
    assert not issues
    wb = make_wb(tmp_path, {"parametros": set_param("dem.mc.bootstrap.block_months", base=6, unit="months")})
    d = run_demand(make_sc(tmp_path, n=100, demand_workbook=wb, demand_history=str(h)))
    mon = d.fields["t"].sel(direction="in").sum(axis=(3, 4))  # [sim, year, month]
    assert mon[:, -1].std(axis=0).mean() > 0
    assert any("Bootstrap de residuos: 48 meses" in n for n in d.notes)


def test_history_validation(tmp_path):
    bad = synthetic_history(years=(2024,)).assign(category="cemento_x")
    h = tmp_path / "bad.xlsx"
    with pd.ExcelWriter(h, engine="openpyxl") as xw:
        bad.to_excel(xw, sheet_name="carga", index=False)
    _, issues = load_history(h)
    assert any("categorías desconocidas" in i for i in issues)


def test_forecast_cli(tmp_path, monkeypatch, capsys):
    import gls.reports as rep
    monkeypatch.setattr(rep, "OUTPUTS", tmp_path)
    sc = make_sc(tmp_path, n=20)
    assert rep.main([str(tmp_path / "sc.yaml")]) == 0
    assert (tmp_path / f"demanda_{sc.name}.xlsx").exists()


# --------------------------------------------------------------------------- inputs 1 y 2
def path_sheets(years, values, drop_growth=True):
    def sendas(df):
        return pd.DataFrame({"year": years, "residents": values})

    def meta(df):
        return pd.DataFrame([{"driver": "residents", "unit": "persons", **META}])

    def par(df):
        return df[df["id"] != "dem.growth.residents"] if drop_growth else df
    return {"sendas": sendas, "sendas_meta": meta, "parametros": par}


def test_residents_path(tmp_path):
    years = list(range(2025, 2062))
    vals = [30265 * (1.01 ** (y - 2025)) for y in years]
    wb = make_wb(tmp_path, path_sheets(years, vals))
    d = run_demand(make_sc(tmp_path, n=3, demand_workbook=wb))
    r = d.fields["residents"].values
    assert r[0, 10] / r[0, 0] == pytest.approx(1.01 ** 10, rel=1e-5)
    assert any("senda anual" in n for n in d.notes)


def test_path_and_growth_defined_twice_fails(tmp_path):
    years = list(range(2025, 2062))
    wb = make_wb(tmp_path, path_sheets(years, [30265] * len(years), drop_growth=False))
    res = run_all(make_sc(tmp_path, n=3, demand_workbook=wb), execute_chain=False)
    assert next(r for r in res if r.check == "demanda.valores").failed


def test_incomplete_path_fails(tmp_path):
    years = list(range(2025, 2040))
    wb = make_wb(tmp_path, path_sheets(years, [30265] * len(years)))
    res = run_all(make_sc(tmp_path, n=3, demand_workbook=wb), execute_chain=False)
    assert next(r for r in res if r.check == "demanda.sendas").failed


def gdp_sheets(rate=0.02):
    years = list(range(2025, 2062))

    def sendas(df):
        return pd.DataFrame({"year": years, "gdp_growth": [None] + [rate] * (len(years) - 1)})

    def meta(df):
        return pd.DataFrame([{"driver": "gdp_growth", "unit": "1/year", **META}])
    return {"sendas": sendas, "sendas_meta": meta}


def test_tourism_scenarios(tmp_path):
    p = chain(lambda df: df[df["id"] != "dem.growth.visitors"],
              set_param("dem.vis.target_growth", base=0.129, unit="1/year"),
              set_param("dem.vis.target_until", base=2029, unit="year"),
              set_param("dem.vis.organico.target_elast", base=0.5),
              set_param("dem.vis.organico.gdp_elast", base=1.8),
              set_param("dem.vis.limitado.gdp_elast", base=0.8))
    wb = make_wb(tmp_path, {"parametros": p, **gdp_sheets(0.02)})
    org = run_demand(make_sc(tmp_path, n=2, demand_workbook=wb)).fields["visitors"].values[0]
    low = run_demand(make_sc(tmp_path, n=2, demand_workbook=wb, tourism_scenario="limitado")).fields["visitors"].values[0]
    g = org[1:] / org[:-1] - 1
    assert g[0] == pytest.approx(0.0645, rel=1e-4) and g[3] == pytest.approx(0.0645, rel=1e-4)      # 2026–2029
    assert g[4] == pytest.approx(1.8 * 0.02, rel=1e-4)                                     # 2030
    assert (low[1:] / low[:-1] - 1) == pytest.approx(0.8 * 0.02, rel=1e-4)
    res = run_all(make_sc(tmp_path, n=2, demand_workbook=wb, tourism_scenario="no_existe"), execute_chain=False)
    assert next(r for r in res if r.check == "demanda.turistas").failed


def test_tourism_noise_mean_preserving(tmp_path):
    p = chain(lambda df: df[df["id"] != "dem.growth.visitors"],
              set_param("dem.vis.organico.gdp_elast", base=1.0),
              set_param("dem.vis.noise_sd", base=0.08))
    wb = make_wb(tmp_path, {"parametros": p, **gdp_sheets(0.02)})
    v = run_demand(make_sc(tmp_path, n=4000, demand_workbook=wb)).fields["visitors"].values
    assert v[:, 0] == pytest.approx(290404)
    assert v[:, 10].mean() / (290404 * 1.02 ** 10) == pytest.approx(1.0, abs=0.01)
    assert v[:, 10].std() / v[:, 10].mean() == pytest.approx(0.08, abs=0.01)


def test_driver_mode_total(tmp_path):
    wb = make_wb(tmp_path, {"parametros": set_param("dem.growth.residents", base=0.01)})
    d = run_demand(make_sc(tmp_path, n=2, demand_workbook=wb, driver_mode="total"))
    t = d.fields["t"]
    cem = t.sel(direction="in", category="cemento").sum(axis=(2, 3))[0]
    viv = t.sel(direction="in", category="viveres").sum(axis=(2, 3))[0]
    assert cem[10] / cem[0] == pytest.approx(viv[10] / viv[0])                  # misma senda


def test_intensity_linked_to_gdp(tmp_path):
    years = list(range(2025, 2062))

    def sendas(df):
        return pd.DataFrame({"year": years, "gdp_growth": [None] + [0.02] * (len(years) - 1)})

    def meta(df):
        return pd.DataFrame([{"driver": "gdp_growth", "unit": "1/year", **META}])
    p = chain(set_param("dem.int.gdp.slope", base=1.985), set_param("dem.int.gdp.intercept", base=-0.0336, unit="1/year"))
    wb = make_wb(tmp_path, {"parametros": p, "sendas": sendas, "sendas_meta": meta})
    sc = make_sc(tmp_path, n=2, demand_workbook=wb, intensity_driver="gdp")
    d = run_demand(sc)
    viv = d.fields["t"].sel(direction="in", category="viveres").sum(axis=(2, 3))[0]
    g = -0.0336 + 1.985 * 0.02
    assert viv[10] / viv[0] == pytest.approx((1 + g) ** 10, rel=1e-4)
    res = run_all(sc, execute_chain=False)
    assert next(r for r in res if r.check == "demanda.intensidad").status is Status.WARN
    # pendiente con incertidumbre y ruido anual: dispersión > 0 y media centrada
    p2 = chain(p, set_param("dem.int.gdp.slope", base=1.985, low=1.6, high=2.37, distribution="normal"),
               set_param("dem.int.gdp.sigma", base=0.034, unit="1/year"))
    wb2 = make_wb(tmp_path, {"parametros": p2, "sendas": sendas, "sendas_meta": meta})
    d2 = run_demand(make_sc(tmp_path, n=2000, demand_workbook=wb2, intensity_driver="gdp"))
    v2 = d2.fields["t"].sel(direction="in", category="viveres").sum(axis=(2, 3))
    ratio = v2[:, 10] / v2[:, 0]
    assert ratio.std() > 0.05 and ratio.mean() == pytest.approx((1 + g) ** 10, rel=0.02)


def test_gdp_driver_without_path_fails(tmp_path):
    p = chain(set_param("dem.int.gdp.slope", base=1.985), set_param("dem.int.gdp.intercept", base=-0.0336, unit="1/year"))
    wb = make_wb(tmp_path, {"parametros": p})
    res = run_all(make_sc(tmp_path, n=2, demand_workbook=wb, intensity_driver="gdp"), execute_chain=False)
    assert next(r for r in res if r.check == "demanda.intensidad").failed


def test_intensity_level_noise_is_transitory(tmp_path):
    years = list(range(2025, 2062))

    def sendas(df):
        return pd.DataFrame({"year": years, "gdp_growth": [None] + [0.02] * (len(years) - 1)})

    def meta(df):
        return pd.DataFrame([{"driver": "gdp_growth", "unit": "1/year", **META}])
    p = chain(set_param("dem.int.gdp.slope", base=1.0), set_param("dem.int.gdp.intercept", base=0.0, unit="1/year"),
              set_param("dem.int.gdp.sigma_level", base=0.08))
    wb = make_wb(tmp_path, {"parametros": p, "sendas": sendas, "sendas_meta": meta})
    d = run_demand(make_sc(tmp_path, n=4000, demand_workbook=wb, intensity_driver="gdp"))
    v = d.fields["t"].sel(direction="in", category="viveres").sum(axis=(2, 3))     # [sim, year]
    r10, r36 = v[:, 10] / v[:, 0], v[:, 36] / v[:, 0]
    assert r10.mean() == pytest.approx(1.02 ** 10, rel=0.01)
    # transitorio: la dispersión no crece con el horizonte
    assert (r36 / 1.02 ** 36).std() == pytest.approx((r10 / 1.02 ** 10).std(), rel=0.1)


def test_constant_intensity_with_level_noise(tmp_path):
    wb = make_wb(tmp_path, {"parametros": chain(set_param("dem.growth.intensity", base=0.0, unit="1/year"),
                                                set_param("dem.int.sigma_level", base=0.084))})
    d = run_demand(make_sc(tmp_path, n=4000, demand_workbook=wb))
    v = d.fields["t"].sel(direction="in", category="viveres").sum(axis=(2, 3))
    r10, r36 = v[:, 10] / v[:, 0], v[:, 36] / v[:, 0]
    assert v[:, 0] == pytest.approx(v[0, 0])                       # año base sin ruido
    assert r10.mean() == pytest.approx(1.0, abs=0.01)              # P50 / media sin cambio
    assert r10.std() == pytest.approx(0.084, rel=0.1)
    assert r36.std() == pytest.approx(r10.std(), rel=0.1)          # no se acumula


@pytest.mark.parametrize("rho", [1.0, 0.0])
def test_noise_persistence(tmp_path, rho):
    p = chain(set_param("dem.growth.residents", base=0.01), set_param("dem.int.sigma_level", base=0.084),
              set_param("dem.mc.noise_rho", base=rho))
    wb = make_wb(tmp_path, {"parametros": p})
    d = run_demand(make_sc(tmp_path, n=500, demand_workbook=wb))
    f = np.asarray(d.draws["factor_consumo_por_habitante"])
    tot = annual_inbound_by_island(d).sum(axis=2)
    assert f[:, 0] == pytest.approx(1.0) and tot[:, 0] == pytest.approx(tot[0, 0])
    assert f[:, 1:].mean() == pytest.approx(1.0, abs=0.01)
    if rho == 1.0:   # un único nivel por simulación: trayectorias suaves y crecientes
        assert np.allclose(f[:, 1:], f[:, [1]])
        assert (np.diff(tot[:, 1:], axis=1) > 0).all()
    else:
        assert np.corrcoef(f[:, 5], f[:, 6])[0, 1] == pytest.approx(0.0, abs=0.15)


def test_export_simulations_matches_formula(tmp_path, monkeypatch):
    import gls.reports as rep
    monkeypatch.setattr(rep, "OUTPUTS", tmp_path)
    p = chain(set_param("dem.int.sigma_level", base=0.084), set_param("dem.mc.noise_rho", base=1.0))
    wb = make_wb(tmp_path, {"parametros": p})
    sc = make_sc(tmp_path, n=20, demand_workbook=wb, driver_mode="total")
    path, err = rep.export_simulations(str(tmp_path / "sc.yaml"))
    assert path.exists() and err < 1e-5


def test_noise_ramp_opens_gradually(tmp_path):
    p = chain(set_param("dem.int.sigma_level", base=0.084), set_param("dem.mc.noise_rho", base=1.0),
              set_param("dem.mc.noise_ramp_years", base=20, unit="years"))
    wb = make_wb(tmp_path, {"parametros": p})
    f = np.asarray(run_demand(make_sc(tmp_path, n=4000, demand_workbook=wb)).draws["factor_consumo_por_habitante"])
    sd = np.log(f).std(axis=0)
    assert sd[0] == 0 and sd[5] == pytest.approx(0.084 * 5 / 20, rel=0.1)
    assert sd[20] == pytest.approx(0.084, rel=0.1) and sd[30] == pytest.approx(0.084, rel=0.1)
    assert f[:, 10].mean() == pytest.approx(1.0, abs=0.01)
