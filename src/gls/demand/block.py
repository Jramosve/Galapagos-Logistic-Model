"""B1 Demanda — Monte Carlo en tres capas (CLAUDE.md, spec v0.2).

t[sim, año, mes, isla, cat] = T0 · mix_c · d_c · I_g(c)(sim, año, mes) · s_c,mes / 12 · ε(sim, año, mes, c) · r_i,c

- T0: base anual (dem.cargo.in.2025.total). mix_c: composición calibrada
  (dem.cargo.mix.share.*) o, si no existe, la de 2019 (dem.cargo.mix2019.share.*).
- I_g: índice del driver de la categoría, igual a 1 en el año base (calibración
  por construcción, por categoría):
  · consumo = (R0·w_res·G_res + V·n/365·Σ s_seg·w_seg) / E0, con visitantes
    limitados por el techo del régimen y eventos sobre visitantes o consumo;
  · construcción y agropecuario = (1 + g)^t, con sus eventos.
- Capa 1 (drivers): crecimientos muestreados por simulación (dem.growth.*,
  incluida la tendencia de la intensidad por habitante del consumo, dem.growth.intensity);
  Dirichlet sobre composición (d_c) y reparto por isla (r_i,c) si hay α;
  block bootstrap de residuos mensuales (ε) si hay históricos y longitud de bloque.
- Capa 2 (régimen): techo de visitantes por régimen, fijado o aleatorio.
- Capa 3 (eventos): Poisson por año, duración en meses e impacto relativo.

Cada capa sin parámetros se desactiva y queda anotada en `notes`. Nada se
rellena: salidas sin coeficiente y m³ sin densidad quedan en NaN.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from gls.config.categories import load_categories
from gls.config.registry import Registry
from gls.config.vocab import DESTINATION_ISLANDS, DIRECTIONS, VISITOR_SEGMENTS
from gls.contracts import DemandCube, new_cube
from gls.stats import sample

from .calibration import residuals as hist_residuals
from .population import DAYS_PER_YEAR, LODGING_PREFIX, residents_by_island

MONTHS = list(range(1, 13))
SEGMENTS = ("residents", *VISITOR_SEGMENTS, "temporary")
GROUP_OF_DRIVER = {"consumo": "consumo", "construccion": "construccion", "agropecuario": "agropecuario"}


# --------------------------------------------------------------------------- inputs
def horizon_years(reg: Registry) -> list[int]:
    base = int(reg.get("dem.base_year"))
    end = int(reg.get("fin.horizon.start_year") + reg.get("fin.horizon.years") - 1)
    return list(range(base, end + 1))


def base_mix(reg: Registry) -> tuple[list[str], np.ndarray, str]:
    for prefix in ("dem.cargo.mix.share.", "dem.cargo.mix2019.share."):
        ps = reg.select(prefix)
        if ps:
            return [p.category for p in ps], np.array([p.base for p in ps], dtype=float), prefix
    raise KeyError("Sin composición base (dem.cargo.mix.share.* ni dem.cargo.mix2019.share.*)")


def island_split(reg: Registry, cats: list[str], notes: list[str]) -> np.ndarray:
    """[isla, categoría]. Por categoría si está en el libro; si no, el reparto de la carga total (dem.cargo.island.share.*)."""
    tot = np.array([reg.get(f"dem.cargo.island.share.{i}") for i in DESTINATION_ISLANDS], dtype=float)
    tot = tot / tot.sum()
    if any(reg.param(f"dem.cargo.island.share.{i}").status == "supuesto" for i in DESTINATION_ISLANDS):
        notes.append("Reparto por isla provisional (supuesto): input pendiente de incorporar")
    out = np.empty((len(DESTINATION_ISLANDS), len(cats)))
    fallback = []
    for k, c in enumerate(cats):
        ids = [f"dem.island_split.{c}.share.{i}" for i in DESTINATION_ISLANDS]
        if all(x in reg for x in ids):
            out[:, k] = [reg.get(x) for x in ids]
        else:
            out[:, k] = tot
            fallback.append(c)
    if fallback:
        notes.append(f"Reparto por isla de la carga total (sin reparto por categoría) en: {', '.join(fallback)}")
    return out


def seasonality(reg: Registry, cats: list[str], notes: list[str]) -> np.ndarray:
    """[categoría, 12], media 1: perfil propio (dem.season.<cat>.mXX) o, si no lo hay, el común (dem.season.all.mXX)."""
    out = np.ones((len(cats), 12))
    flat = []
    for k, c in enumerate(cats):
        ids = [f"dem.season.{c}.m{m:02d}" for m in MONTHS]
        if not all(x in reg for x in ids):                      # perfil común a todas las categorías (fila «all»)
            ids = [f"dem.season.all.m{m:02d}" for m in MONTHS]
        if all(x in reg for x in ids):
            v = np.array([reg.get(x) for x in ids], dtype=float)
            out[k] = v / v.mean()
        else:
            flat.append(c)
    if flat:
        notes.append(f"Estacionalidad plana (sin perfil en el libro) en: {', '.join(flat)}")
    return out


def path_index(reg: Registry, driver: str, years: list[int]) -> np.ndarray | None:
    """Senda anual dem.path.<driver>.<año> normalizada al año base, o None si no hay senda."""
    if not reg.select(f"dem.path.{driver}."):
        return None
    missing = [y for y in years if f"dem.path.{driver}.{y}" not in reg]
    if missing:
        raise KeyError(f"Senda {driver} incompleta: faltan {missing[:5]}{'…' if len(missing) > 5 else ''}")
    v = np.array([reg.get(f"dem.path.{driver}.{y}") for y in years], dtype=float)
    return v / v[0]


def level_noise(reg: Registry, rng, n: int, Y: int, sd: float) -> np.ndarray:
    """Factor multiplicativo de ruido de nivel [n, Y], 1 en el año base y media 1 (exp(u − σ²/2)).

    Persistencia dem.mc.noise_rho (AR(1) estacionario desde el primer año proyectado):
    1 = un único nivel por simulación para todo el horizonte (trayectorias suaves);
    0 = independiente cada año. Sin el parámetro, 0.
    Rampa dem.mc.noise_ramp_years (opcional): la desviación crece linealmente desde 0 en el año
    base hasta su valor completo en ese número de años (abanico en forma de cono).
    """
    rho = float(reg.get("dem.mc.noise_rho")) if "dem.mc.noise_rho" in reg else 0.0
    u = np.zeros((n, Y))
    if Y > 1:
        u[:, 1] = rng.normal(0.0, sd, n)
        eps = rng.normal(0.0, sd, size=(n, Y))
        k = np.sqrt(max(0.0, 1 - rho ** 2))
        for t in range(2, Y):
            u[:, t] = rho * u[:, t - 1] + k * eps[:, t]
    if "dem.mc.noise_ramp_years" in reg:                    # la incertidumbre se abre con el plazo
        T = float(reg.get("dem.mc.noise_ramp_years"))
        w = np.minimum(1.0, np.arange(Y) / T)[None, :]
        u = u * w
        f = np.exp(u - (sd * w) ** 2 / 2)
    else:
        f = np.exp(u - sd ** 2 / 2)
    f[:, 0] = 1.0
    return f


def visitor_growth(reg: Registry, rng, n: int, years: list[int], scenario: str, notes: list[str]) -> np.ndarray:
    """Factor de visitantes [n, Y] (1 en el año base), antes del techo del régimen (input 2).

    Escenario `scenario` (hoja parametros, ids dem.vis.<escenario>.*):
    - hasta dem.vis.target_until: g = target_elast × dem.vis.target_growth (objetivo nacional),
      si el escenario define target_elast; si no, la regla del PIB desde el primer año;
    - después: g = gdp_elast × crecimiento del PIB (senda dem.path.gdp_growth).
    Ruido de nivel (MC): level_noise con σ = dem.vis.noise_sd y persistencia dem.mc.noise_rho.
    Sin dem.vis.<escenario>.*: tasa constante dem.growth.visitors (compatibilidad).
    """
    Y, tt = len(years), np.arange(len(years))
    pre = f"dem.vis.{scenario}."
    if not reg.select(pre):
        if "dem.growth.visitors" not in reg:
            raise KeyError(f"Escenario de turistas '{scenario}' no definido (dem.vis.{scenario}.*)")
        gv = sample(reg.param("dem.growth.visitors"), rng, n)
        return (1 + gv[:, None]) ** tt[None, :]
    gdp = np.array([reg.get(f"dem.path.gdp_growth.{y}") for y in years[1:]])
    eg = sample(reg.param(pre + "gdp_elast"), rng, n)[:, None]
    g = eg * gdp[None, :]                                                    # [n, Y-1]
    if pre + "target_elast" in reg:
        until = int(reg.get("dem.vis.target_until"))
        et = sample(reg.param(pre + "target_elast"), rng, n)[:, None]
        early = np.array([y <= until for y in years[1:]])[None, :]
        g = np.where(early, et * reg.get("dem.vis.target_growth"), g)
    f = np.concatenate([np.ones((n, 1)), np.cumprod(1 + g, axis=1)], axis=1)
    if "dem.vis.noise_sd" in reg:
        f = f * level_noise(reg, rng, n, Y, reg.get("dem.vis.noise_sd"))
    notes.append(f"Turistas: escenario '{scenario}'" + (" con ruido anual" if "dem.vis.noise_sd" in reg else ""))
    return f


# --------------------------------------------------------------------------- capas
def _regime(reg: Registry, regime: str, rng, n: int, notes: list[str]) -> tuple[np.ndarray, np.ndarray, list[str]]:
    ids = [p.id.rsplit(".", 1)[1] for p in reg.select("dem.regime.share.")]
    if not ids:
        raise KeyError("Sin regímenes en el libro de demanda (hoja regimenes)")
    if regime == "aleatorio":
        probs = np.array([reg.get(f"dem.regime.share.{r}") for r in ids])
        pick = rng.choice(len(ids), size=n, p=probs / probs.sum())
    elif regime in ids:
        pick = np.full(n, ids.index(regime))
    else:
        raise KeyError(f"Régimen '{regime}' no definido; disponibles: {ids} o 'aleatorio'")
    cap = np.array([reg.get(f"dem.regime.{r}.visitor_cap") if f"dem.regime.{r}.visitor_cap" in reg else np.inf for r in ids])
    start = np.array([reg.get(f"dem.regime.{r}.start_year") if f"dem.regime.{r}.start_year" in reg else np.inf for r in ids])
    notes.append(f"Régimen: {regime}" + (f" ({', '.join(ids)})" if regime == "aleatorio" else ""))
    return cap[pick], start[pick], [ids[i] for i in pick]


def _events(reg: Registry, rng, n: int, years: list[int], notes: list[str]) -> dict[str, np.ndarray]:
    """Multiplicadores [sim, año·mes] por grupo."""
    L = len(years) * 12
    mult = {g: np.ones((n, L)) for g in ("consumo", "visitantes", "construccion", "agropecuario", "all")}
    ids = sorted({p.id.split(".")[2] for p in reg.select("dem.event.")})
    if not ids:
        notes.append("Sin eventos extraordinarios (hoja eventos vacía)")
        return mult
    for e in ids:
        rate, dur = reg.get(f"dem.event.{e}.rate"), int(reg.get(f"dem.event.{e}.duration"))
        impact, group = reg.get(f"dem.event.{e}.impact"), reg.param(f"dem.event.{e}.rate").category
        first = int(reg.get(f"dem.event.{e}.start_year")) if f"dem.event.{e}.start_year" in reg else years[0] + 1
        active = np.array([y >= first for y in years])
        counts = rng.poisson(rate, size=(n, len(years))) * active
        for s, y in zip(*np.nonzero(counts)):
            for _ in range(counts[s, y]):
                m0 = y * 12 + rng.integers(12)
                mult[group][s, m0:m0 + dur] *= 1 + impact
    notes.append(f"Eventos activos: {', '.join(ids)}")
    return mult


def _bootstrap(reg: Registry, history: pd.DataFrame | None, cats: list[str], rng, n: int, L: int,
               notes: list[str]) -> np.ndarray | None:
    if "dem.mc.bootstrap.block_months" not in reg:
        notes.append("Bootstrap de residuos desactivado (sin longitud de bloque)")
        return None
    if history is None:
        notes.append("Bootstrap de residuos desactivado (sin históricos en el escenario)")
        return None
    excl = None
    if "dem.mc.bootstrap.exclude_from" in reg and "dem.mc.bootstrap.exclude_to" in reg:
        excl = (int(reg.get("dem.mc.bootstrap.exclude_from")), int(reg.get("dem.mc.bootstrap.exclude_to")))
    res = hist_residuals(history, cats, excl)
    r = res.to_numpy()                                      # [T, C] o [T, 1] si es agregado
    if list(res.columns) == ["all"]:
        r = np.repeat(r, len(cats), axis=1)                 # mismo ruido para todas las categorías
        notes.append("Residuos agregados (sin desglose por categoría): mismo ruido mensual en todas las categorías")
    b = int(reg.get("dem.mc.bootstrap.block_months"))
    if len(r) < b:
        notes.append(f"Bootstrap desactivado: {len(r)} meses de residuos < bloque de {b}")
        return None
    e = np.exp(r)
    e = e / e.mean(axis=0, keepdims=True)                   # media 1 por categoría
    nb = -(-L // b)
    starts = rng.integers(0, len(r) - b + 1, size=(n, nb))
    idx = (starts[:, :, None] + np.arange(b)).reshape(n, -1)[:, :L]
    notes.append(f"Bootstrap de residuos: {len(r)} meses, bloques de {b}" + (f", sin {excl[0]}–{excl[1]}" if excl else ""))
    return e[idx]                                           # [n, L, C]


# --------------------------------------------------------------------------- motor
def intensity_growth(reg: Registry, rng, n: int, years: list[int], driver: str, notes: list[str]) -> np.ndarray:
    """Factor de intensidad del consumo por habitante equivalente [n, Y] (1 en el año base).

    - gdp: g(y) = dem.int.gdp.intercept + b · PIB(y), con b ~ dem.int.gdp.slope (muestreada por
      simulación). Ruido opcional: dem.int.gdp.sigma (en el crecimiento, acumulativo) o
      dem.int.gdp.sigma_level (en el nivel, transitorio: factor exp(u − σ²/2) por año);
      PIB = senda dem.path.gdp_growth.
    - fixed: tasa dem.growth.intensity (muestreada por simulación) y, si está definido,
      ruido de nivel transitorio dem.int.sigma_level (no se acumula: el P50 no cambia).
    """
    Y = len(years)
    if driver == "gdp":
        gdp = np.array([reg.get(f"dem.path.gdp_growth.{y}") for y in years[1:]])
        b = sample(reg.param("dem.int.gdp.slope"), rng, n)[:, None]
        g = reg.get("dem.int.gdp.intercept") + b * gdp[None, :]
        if "dem.int.gdp.sigma" in reg:                     # ruido en el crecimiento (se acumula)
            g = g + rng.normal(0.0, reg.get("dem.int.gdp.sigma"), size=g.shape)
        f = np.concatenate([np.ones((n, 1)), np.cumprod(1 + g, axis=1)], axis=1)
        if "dem.int.gdp.sigma_level" in reg:               # ruido de nivel (no se acumula)
            f = f * level_noise(reg, rng, n, Y, reg.get("dem.int.gdp.sigma_level"))
        notes.append("Intensidad del consumo ligada al PIB (regresión ALG; pendiente muestreada y ruido anual)")
        return f
    gi = sample(reg.param("dem.growth.intensity"), rng, n) if "dem.growth.intensity" in reg else np.zeros(n)
    f = (1 + gi[:, None]) ** np.arange(Y)[None, :]
    if "dem.int.sigma_level" in reg:                       # ruido de nivel (no se acumula)
        sd = reg.get("dem.int.sigma_level")
        f = f * level_noise(reg, rng, n, Y, sd)
        rho = reg.get("dem.mc.noise_rho") if "dem.mc.noise_rho" in reg else 0.0
        notes.append(f"Consumo por habitante con ruido de nivel (σ {sd:.1%}, persistencia {rho:g})")
    return f


def run(reg: Registry, n_sims: int, seed: int, history: pd.DataFrame | None = None,
        regime: str = "actual", intensity_driver: str = "fixed", tourism_scenario: str = "organico",
        driver_mode: str = "por_categoria") -> DemandCube:
    rng = np.random.default_rng(seed)
    notes: list[str] = []
    years = horizon_years(reg)
    Y, I, n = len(years), len(DESTINATION_ISLANDS), n_sims
    tt = np.arange(Y)
    cats, mix, mix_src = base_mix(reg)
    C = len(cats)
    if mix_src.startswith("dem.cargo.mix2019"):
        notes.append("Composición 2019 de OIM (peso bruto) sobre la base anual: base de pesaje pendiente")
    drivers = load_categories()
    group = [drivers[c]["driver"] for c in cats]
    if driver_mode == "total":
        group = ["consumo"] * len(cats)
        notes.append("Modo total: todas las categorías siguen población estática × consumo por habitante "
                     "(regresión estimada sobre la carga total)")
    T0 = reg.get("dem.cargo.in.2025.total")
    split = island_split(reg, cats, notes)
    season = seasonality(reg, cats, notes)

    # capa 1: drivers
    g = {k: sample(reg.param(f"dem.growth.{k}"), rng, n) for k in ("construction", "agro")}
    G = {k: (1 + v[:, None]) ** tt[None, :] for k, v in g.items()}  # [n, Y]
    G["intensity"] = intensity_growth(reg, rng, n, years, intensity_driver, notes)
    res_path = path_index(reg, "residents", years)                  # input 1
    if res_path is not None:
        G["residents"] = np.broadcast_to(res_path, (n, Y))
        notes.append("Residentes: senda anual del libro (input 1)")
    else:
        G["residents"] = (1 + sample(reg.param("dem.growth.residents"), rng, n)[:, None]) ** tt[None, :]
    G["visitors"] = visitor_growth(reg, rng, n, years, tourism_scenario, notes)  # input 2

    # capa 2: régimen (techo de visitantes)
    cap, start, picked = _regime(reg, regime, rng, n, notes)
    V0 = reg.get("dem.visitors.total.2025")
    yrs = np.array(years)[None, :]
    v_fac = np.where(yrs >= start[:, None], np.minimum(G["visitors"], cap[:, None] / V0), G["visitors"])

    # consumo: componentes del año base
    R0 = reg.get("dem.pop.res.total") + (reg.get("dem.pop.temp.total") if "dem.pop.temp.total" in reg else 0.0)
    w = {s: reg.get(f"dem.int.rel.{s}") for s in ("residents", *VISITOR_SEGMENTS)}
    shares = {p.id[len(LODGING_PREFIX):]: p.base for p in reg.select(LODGING_PREFIX)}
    r_comp = R0 * w["residents"]
    v_comp = V0 * reg.get("dem.visitors.stay_nights") / DAYS_PER_YEAR * sum(shares[s] * w[s] for s in VISITOR_SEGMENTS)
    E0 = r_comp + v_comp

    # capa 3: eventos
    ev = _events(reg, rng, n, years, notes)
    L = Y * 12
    rep = lambda a: np.repeat(a, 12, axis=1)  # [n, Y] → [n, Y·12]
    idx = {
        "consumo": (r_comp * rep(G["residents"]) + v_comp * rep(v_fac) * ev["visitantes"]) / E0 * ev["consumo"]
                   * rep(G["intensity"]),
        "construccion": rep(G["construction"]) * ev["construccion"],
        "agropecuario": rep(G["agro"]) * ev["agropecuario"],
    }
    idx = {k: v * ev["all"] for k, v in idx.items()}

    # Dirichlet
    if "dem.mc.dirichlet.alpha_mix" in reg:
        a = reg.get("dem.mc.dirichlet.alpha_mix")
        d_mult = rng.dirichlet(a * mix, size=n) / mix
        notes.append(f"Dirichlet sobre composición, α = {a:g}")
    else:
        d_mult = np.ones((n, C))
        notes.append("Dirichlet sobre composición desactivado (sin α)")
    split_s = np.broadcast_to(split, (n, I, C)).copy()
    if "dem.mc.dirichlet.alpha_island" in reg:
        a = reg.get("dem.mc.dirichlet.alpha_island")
        for k in range(C):
            pos = split[:, k] > 0
            split_s[:, pos, k] = rng.dirichlet(a * split[pos, k], size=n)
        notes.append(f"Dirichlet sobre reparto por isla, α = {a:g}")
    else:
        notes.append("Dirichlet sobre reparto por isla desactivado (sin α)")

    noise = _bootstrap(reg, history, cats, rng, n, L, notes)

    # ensamblado
    t_arch = np.empty((n, L, C), dtype=np.float32)
    seas = np.tile(season, (1, Y))                           # [C, L]
    for k, c in enumerate(cats):
        t_arch[:, :, k] = T0 * mix[k] * d_mult[:, k:k + 1] * idx[group[k]] * seas[k][None, :] / 12
    t_arch = t_arch.reshape(n, Y, 12, C)
    if noise is not None:
        # El bootstrap mensual solo redistribuye la carga dentro de cada año (irregularidad de las
        # escalas): el total anual se conserva, porque la variabilidad anual ya la recogen los drivers.
        annual = t_arch.sum(axis=2, keepdims=True)
        t_arch = t_arch * noise.reshape(n, Y, 12, C)
        t_arch *= annual / t_arch.sum(axis=2, keepdims=True)
    t_in = t_arch[:, :, :, None, :] * split_s[:, None, None, :, :]          # [n, Y, 12, I, C]

    out_coef = np.array([reg.get(f"dem.out_coef.{c}") if f"dem.out_coef.{c}" in reg else np.nan for c in cats])
    dens = np.array([reg.get(f"dem.density.{c}") if f"dem.density.{c}" in reg else np.nan for c in cats])
    if np.isnan(out_coef).any():
        notes.append("Salidas en NaN para categorías sin coeficiente: "
                     + ", ".join(c for c, v in zip(cats, out_coef) if np.isnan(v)))
    if np.isnan(dens).any():
        notes.append("m³ en NaN para categorías sin densidad: " + ", ".join(c for c, v in zip(cats, dens) if np.isnan(v)))
    t = np.stack([t_in, (t_in * out_coef).astype(np.float32)], axis=-1)
    m3 = None if np.isnan(dens).all() else (t / dens[None, None, None, None, :, None]).astype(np.float32)

    coords = {"sim": list(range(n)), "year": years, "month": MONTHS, "island": list(DESTINATION_ISLANDS),
              "category": cats, "direction": list(DIRECTIONS)}
    t_cube = new_cube(DemandCube.D, coords, "t/month", values=t)
    m3_cube = new_cube(DemandCube.D, coords, "m3/month", values=m3)

    # PopEq: residentes por isla con su crecimiento; visitantes por isla pendientes (NaN)
    res = residents_by_island(reg)
    pe = np.full((n, Y, 12, I, len(SEGMENTS)), np.nan, dtype=np.float32)
    pe[..., 0] = (np.array([res[i] for i in DESTINATION_ISLANDS])[None, None, None, :]
                  * G["residents"][:, :, None, None])
    if "dem.pop.temp.total" not in reg:
        notes.append("Residentes temporales sin dato (dem.pop.temp.total): excluidos")
    notes.append("Visitantes por isla en NaN en PopEq (falta pernoctación por isla)")
    pcoords = {"sim": coords["sim"], "year": years, "month": MONTHS, "island": list(DESTINATION_ISLANDS),
               "segment": list(SEGMENTS)}
    pop = new_cube(("sim", "year", "month", "island", "segment"), pcoords, "persons", values=pe)

    yc = {"sim": coords["sim"], "year": years}
    res_cube = new_cube(("sim", "year"), yc, "persons", values=(R0 * G["residents"]).astype(np.float32))
    vis_cube = new_cube(("sim", "year"), yc, "visitors/year", values=(V0 * v_fac).astype(np.float32))
    draws = {"factor_consumo_por_habitante": G["intensity"], "factor_construccion": G["construction"],
             "factor_agro": G["agro"], "base_t": T0, "r_comp": r_comp, "v_comp": v_comp, "E0": E0,
             "R0": R0, "V0": V0}
    return DemandCube(fields={"t": t_cube, "m3": m3_cube, "pop_eq": pop, "residents": res_cube, "visitors": vis_cube},
                      stub=False, notes=notes, regimes=picked, draws=draws)
