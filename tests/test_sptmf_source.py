"""Lector del libro de ALG con estadísticas SPTMF y uso de series agregadas en B1.

El libro de estos tests es SINTÉTICO: reproduce el formato, no los datos.
"""
import numpy as np
import openpyxl
import pandas as pd
import pytest

from gls.config.history import load_history
from gls.config.sources import sptmf_workbook as sp
from gls.demand import calibrate
from gls.orchestrator import annual_inbound_by_island, run_demand

from .test_demand_block import NEUTRAL, make_sc, make_wb, set_param  # noqa: F401  (fixture autouse)
from .test_demand_block import _neutral  # noqa: F401


def synthetic_workbook(path):
    wb = openpyxl.Workbook()
    th = wb.active
    th.title = "Traffic Historic"
    r = 4
    summary = {}
    rng = np.random.default_rng(1)
    for y in (2022, 2023, 2024, 2025):
        th.cell(r, 3, y); r += 1
        a = rng.uniform(1000, 2000, 12); b = rng.uniform(300, 500, 12)
        th.cell(r, 3, "BUQUE A"); [th.cell(r, 5 + m, float(a[m])) for m in range(12)]; r += 1
        th.cell(r, 3, None); th.cell(r, 5 + 2, 777.0); r += 1                # segunda escala en marzo
        th.cell(r, 3, "BUQUE B*"); [th.cell(r, 5 + m, float(b[m])) for m in range(12)]
        th.cell(r, 5 + 5, "3011 GLP"); r += 1
        tot = a + b; tot[2] += 777
        th.cell(r, 3, "Total"); [th.cell(r, 5 + m, float(tot[m])) for m in range(12)]; r += 2
        summary[y] = tot
    th.cell(r, 3, 2026); r += 1
    th.cell(r, 3, "BUQUE A"); [th.cell(r, 5 + m, 1500.0) for m in range(9)]; r += 1
    th.cell(r, 3, "Total"); [th.cell(r, 5 + m, 1500.0 if m < 9 else 0) for m in range(12)]; r += 2
    summary[2026] = np.array([1500.0] * 9 + [1400.0] * 3)                       # 3 meses extrapolados
    th.cell(r, 3, "Estadísticas Resumen"); r += 1
    th.cell(r, 3, "Buque"); r += 1
    for y, v in summary.items():
        th.cell(r, 3, y); [th.cell(r, 5 + m, float(v[m])) for m in range(12)]; r += 1
    th.cell(r, 3, "Promedio Toneladas")
    s1 = wb.create_sheet("Sheet1")
    for k, y in enumerate(range(2022, 2027)):
        s1.cell(5, 10 + k, y); s1.cell(7, 10 + k, 30000 + 100 * k); s1.cell(8, 10 + k, 250000 + 1000 * k)
    s1["D7"], s1["D8"], s1["D9"], s1["G9"] = "Galápagos", "Galapagos Tourism", "Average days ", 8
    wb.save(path)
    return summary


def test_reader(tmp_path):
    p = tmp_path / "df.xlsx"
    summ = synthetic_workbook(p)
    d = sp.read(p)
    ann = d.monthly.groupby("year")["t"].agg(["sum", "count"])
    assert ann.loc[2025, "sum"] == pytest.approx(summ[2025].sum())
    assert ann.loc[2026, "count"] == 9                                        # extrapolados fuera
    assert any("extrapolados" in w for w in d.warnings)
    assert any("GLP" in t for t in d.text_cells)
    assert (d.calls.query("year == 2024 and vessel == 'BUQUE A' and month == 3")["call"] == 2).any()
    assert d.calls.query("vessel == 'BUQUE B'")["flags"].eq("*").all()
    assert d.stay_days == 8 and d.population[2026] == 30400


def test_aggregate_history_bootstrap(tmp_path):
    p = tmp_path / "df.xlsx"
    synthetic_workbook(p)
    h = tmp_path / "hist.xlsx"
    with pd.ExcelWriter(h, engine="openpyxl") as xw:
        sp.to_history(sp.read(p)).to_excel(xw, sheet_name="carga", index=False)
    df, issues = load_history(h)
    assert not issues
    cal = calibrate(df, ["cemento", "viveres"], exclude=(2023, 2023))
    assert list(cal.season.index) == ["all"] and 2023 not in cal.years
    assert list(cal.residuals.columns) == ["all"]
    wb = make_wb(tmp_path, {"parametros": set_param("dem.mc.bootstrap.block_months", base=2, unit="months")})
    d = run_demand(make_sc(tmp_path, n=50, demand_workbook=wb, demand_history=str(h)))
    assert any("Residuos agregados" in n for n in d.notes)
    assert annual_inbound_by_island(d)[:, 0].sum(axis=1).std() > 0


def test_missing_history_file_is_a_warning(tmp_path):
    wb = make_wb(tmp_path, {"parametros": set_param("dem.mc.bootstrap.block_months", base=2, unit="months")})
    d = run_demand(make_sc(tmp_path, n=5, demand_workbook=wb, demand_history="data/raw/no_existe.xlsx"))
    assert "no disponibles" in d.notes[0]


def test_intensity_growth(tmp_path):
    wb = make_wb(tmp_path, {"parametros": set_param("dem.growth.intensity", base=0.02, unit="1/year")})
    d = run_demand(make_sc(tmp_path, n=5, demand_workbook=wb))
    t = d.fields["t"]
    viv = t.sel(direction="in", category="viveres").sum(axis=(2, 3))       # [sim, year]
    cem = t.sel(direction="in", category="cemento").sum(axis=(2, 3))
    assert viv[0, 10] / viv[0, 0] == pytest.approx(1.02 ** 10, rel=1e-4)
    assert cem[0, 10] == pytest.approx(cem[0, 0], rel=1e-6)                 # construcción no cambia
