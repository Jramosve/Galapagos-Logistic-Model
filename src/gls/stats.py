"""Muestreo de parámetros del registro (común a todos los bloques; sin percentiles de resultados).

Convención de rangos: triangular → low = mínimo, high = máximo;
normal y lognormal → low/high = P5/P95 (lognormal: base = mediana).
"""
from __future__ import annotations

import numpy as np

from gls.config.registry import Param

Z95 = 1.6448536269514722  # cuantil 0,95 de la normal estándar (constante matemática)


def sample(p: Param, rng: np.random.Generator, n: int) -> np.ndarray:
    d = p.distribution
    if d == "fixed" or p.low is None or p.high is None or p.low == p.high:
        return np.full(n, p.base, dtype=float)
    if d == "triangular":
        return rng.triangular(p.low, p.base, p.high, n)
    if d == "normal":
        return rng.normal(p.base, (p.high - p.low) / (2 * Z95), n)
    if d == "lognormal":
        sigma = np.log(p.high / p.low) / (2 * Z95)
        return p.base * np.exp(rng.normal(0.0, sigma, n))
    raise ValueError(f"{p.id}: distribución '{d}' no soportada para muestreo")
