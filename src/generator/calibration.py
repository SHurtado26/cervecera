"""Calibración de la estacionalidad anual con el índice del DANE (mejora 2).

Qué se calibra y qué no:
- La FORMA de enero a noviembre: dos pares de términos de Fourier ajustados por mínimos
  cuadrados al logaritmo de los factores estacionales mensuales del DANE (sin 2020-2021).
- Diciembre NO se calibra con el DANE: ese índice incluye tabaco y ventas de cadenas, y el
  pico de cerveza en tiendas de barrio debería ser menor (decisión D22). Se usa el supuesto
  de config/generator.yaml y se reporta, para comparar, el efecto que implicaría el DANE.
- La tendencia tampoco se calibra: se reporta el crecimiento real del índice como referencia.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from src.config import ROOT
from src.features.qc import seasonal_factors_dane

PROCESSED = ROOT / "data" / "processed"
SYNTHETIC = ROOT / "data" / "synthetic"


def fourier_design(day_of_year: np.ndarray, n_terms: int) -> np.ndarray:
    """Columnas sin(2πk·d/365.25) y cos(2πk·d/365.25) para k = 1..n_terms."""
    angle = 2 * np.pi * np.asarray(day_of_year, dtype=float) / 365.25
    cols = []
    for k in range(1, n_terms + 1):
        cols += [np.sin(k * angle), np.cos(k * angle)]
    return np.column_stack(cols)


def fourier_value(day_of_year: np.ndarray, coefs: list[float]) -> np.ndarray:
    n_terms = len(coefs) // 2
    return fourier_design(day_of_year, n_terms) @ np.asarray(coefs)


def calibrate_seasonality(n_terms: int = 2) -> dict:
    dane = pd.read_parquet(PROCESSED / "dane_emc_alcohol_monthly.parquet")
    sf = seasonal_factors_dane(dane)
    mid_doy = pd.to_datetime([f"2019-{m:02d}-15" for m in sf["month_of_year"]]).day_of_year.values
    y = np.log(sf["mean"].to_numpy())

    fit = sf["month_of_year"] <= 11
    x = np.column_stack([np.ones(fit.sum()), fourier_design(mid_doy[fit], n_terms)])
    beta, *_ = np.linalg.lstsq(x, y[fit], rcond=None)
    pred = x @ beta
    ss_res = float(((y[fit] - pred) ** 2).sum())
    ss_tot = float(((y[fit] - y[fit].mean()) ** 2).sum())

    coefs = beta[1:].tolist()
    dec_fourier = beta[0] + fourier_value(np.array([mid_doy[11]]), coefs)[0]
    dec_implied_pct = float(np.exp(y[11] - dec_fourier) - 1)

    annual = dane.assign(year=dane["month"].dt.year).groupby("year")["index_real"].mean()
    growth = float((annual.loc[2025] / annual.loc[2022]) ** (1 / 3) - 1)

    return {
        "fourier_terms": n_terms,
        "fourier_coefs": coefs,
        "fit_months": "enero a noviembre",
        "r2_log_factors_jan_nov": 1 - ss_res / ss_tot,
        "dane_december_factor": float(sf.loc[11, "mean"]),
        "dane_implied_december_effect_pct": dec_implied_pct,
        "dane_real_growth_2022_2025_annual_pct": growth,
        "source": "DANE EMC, índices empalmados hoja 1.2, línea bebidas alcohólicas y tabaco, "
        "sin 2020-2021",
    }


def main() -> int:
    SYNTHETIC.mkdir(parents=True, exist_ok=True)
    cal = calibrate_seasonality()
    (SYNTHETIC / "calibration.json").write_text(
        json.dumps(cal, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(cal, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
