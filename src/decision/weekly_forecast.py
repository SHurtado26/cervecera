"""Pronóstico a una semana para cada semana de 2025, insumo de la regla de despacho (Fase 8).

El despacho de la semana t se decide al cierre de la semana t-1: el horizonte que importa es
h = 1. Los 12 orígenes de la evaluación (Fases 4-7) dan solo 12 semanas a h = 1 y ninguna de
diciembre, así que aquí se pronostica cada semana de 2025 (52) con el mismo modelo de la Fase 5:

- cada 4 semanas se reajusta la NB censurada (demanda imputada) y LightGBM por cuantiles, con
  semanas objetivo anteriores a origen - 26, y se calibra el rango con las 26 semanas siguientes
  (conformal, igual que la Fase 5);
- con ese modelo se pronostican las 4 semanas siguientes, cada una con los datos observados hasta
  la semana anterior (los rezagos se actualizan cada semana; el modelo, cada 4).

Modelos: lgbm_demanda_cqr (con corrección de agotados) y lgbm_venta_cqr (sin ella).
Uso: python -m src.decision.weekly_forecast -> outputs/decision/weekly_forecasts.parquet
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd

from src.config import ROOT, load_config
from src.models.censored_nb import fit_censored_nb
from src.models.features import build_panel, feature_columns, load_sales, past_covariates
from src.models.quantile import apply_shift, cqr_shift, fit_predict, lgbm_params

OUT = ROOT / "outputs" / "decision"
START = pd.Timestamp("2025-01-06")


def run() -> pd.DataFrame:
    cfg, mcfg = load_config("experiment"), load_config("models")
    cov, cal_weeks = cfg["calibration"]["nominal_coverage"], mcfg["conformal"]["calibration_weeks"]
    stores, m = load_sales()
    weeks = m["weeks"]
    X_past, cols = past_covariates(weeks, stores)
    stype = stores["store_type"].to_numpy()
    panel = build_panel([1], weather="forecast")
    feats = feature_columns(panel)
    t0_idx = weeks.get_loc(START)
    rows = []
    for k, o in enumerate(range(t0_idx, len(weeks), 4)):
        t0 = time.time()
        nb, y_imp = fit_censored_nb(
            m["sales"][:o], m["inventory"][:o], m["stockout_flag"][:o], X_past[:o], cols, stype,
            max_iter=mcfg["censored_nb"]["max_iter"], tol=mcfg["censored_nb"]["tol"],
        )  # fmt: skip
        p = panel[panel["t_idx"] < min(o + 4, len(weeks))].copy()
        dem = np.full(len(p), np.nan)
        known = (p["t_idx"] < o).to_numpy()
        dem[known] = y_imp[p["t_idx"].to_numpy()[known], p["store_idx"].to_numpy()[known]]
        p["demand_imputed"] = dem
        fit_rows = p[p["t_idx"] < o - cal_weeks]
        cal_rows = p[(p["t_idx"] >= o - cal_weeks) & (p["t_idx"] < o)]
        test = p[p["t_idx"] >= o]
        for name, target in (("lgbm_venta_cqr", "sales"), ("lgbm_demanda_cqr", "demand_imputed")):
            seed = cfg["seed"] + 500 + k
            cal_q, test_q = fit_predict(
                fit_rows, target, [cal_rows, test], feats,
                lambda tau, s=seed: lgbm_params(mcfg, tau, s),
            )  # fmt: skip
            q = apply_shift(test_q, cqr_shift(cal_q, cal_rows[target].to_numpy(float), cov))
            rows.append(
                pd.DataFrame(
                    {
                        "model": name,
                        "store_id": test["store_id"].to_numpy(),
                        "week_start": test["week_start"].to_numpy(),
                        "q10": q[:, 0],
                        "q50": q[:, 1],
                        "q90": q[:, 2],
                        "y_obs": test["sales"].to_numpy(float),
                        "y_true": test["demand_true"].to_numpy(float),
                    }
                )
            )
        print(f"bloque {k + 1:2d} {weeks[o].date()}  {time.time() - t0:5.1f} s", flush=True)
    return pd.concat(rows, ignore_index=True)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    fc = run()
    fc.to_parquet(OUT / "weekly_forecasts.parquet", index=False)
    cov = fc.assign(d=(fc["y_obs"] >= fc["q10"]) & (fc["y_obs"] <= fc["q90"])).groupby("model")["d"]
    print(fc.groupby("model")["week_start"].nunique().to_string(), cov.mean().round(3).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
