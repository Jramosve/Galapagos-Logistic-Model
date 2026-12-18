"""Auditoría 16/12/2026: cifras clave de las 8 alternativas viables (Base, P50, frecuencia 13 d) y desglose por partida.

Uso: PYTHONPATH=app:src python docs/auditoria/base_run.py 2045  → outputs/auditoria/by_line_2045.csv
Reproduce lo que enseña «Comparar alternativas» (mismas funciones de app/gestion.py)."""
import sys, time, warnings, logging
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "auditoria"
OUT.mkdir(parents=True, exist_ok=True)
warnings.filterwarnings("ignore"); logging.disable(logging.WARNING)
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "src")]
import numpy as np, pandas as pd
import lib, gestion
tb = lib.tables()
YEAR = int(sys.argv[1]) if len(sys.argv) > 1 else 2045
def sol(a, tests=None, sc="base"):
    t = {gestion.FREQ_ID: 13.0, **(tests or {})}
    return {"preset": a, "cfg": tb.preset(a), "family": tb.preset_family(a), "tests": t, "sc": sc, "name": a}
def run(a, tests=None, sc="base", year=YEAR):
    s = sol(a, tests, sc)
    f = gestion.default_fleet(s, year, today_for_1=False)[0]
    k = gestion.key_results(s, f, year)
    return k
if __name__ == "__main__":
    out = {}
    for a in tb.menu_ids:
        t0 = time.time(); k = run(a)
        c = k["costs"]
        print(a, f"{time.time()-t0:.0f}s", "dem", round(k["demand_p50"]), "fleet", k["fleet"], "e2e", round(k["e2e_mean"],1),
              {i: round(v,1) for i,v in k["e2e_by_island"].items()}, "capex", round(c["capex"]/1e6,1), "opex", round(c["opex"]/1e6,2),
              "usd/t", round(c["opex_per_t"],1), "lines", c["n_ok"], c["n"], flush=True)
        bl = c["by_line"]; bl["alt"] = a; out[a] = bl
    pd.concat(out.values()).to_csv(OUT / f"by_line_{YEAR}.csv", index=False)
