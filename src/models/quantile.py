"""Pronóstico por cuantiles con calibración conformal y corrección de agotados (Fase 5).

Uso: python -m src.models.quantile            (corrida completa, unos 30-60 min)
     python -m src.models.quantile --metrics-only

Para cada uno de los 12 orígenes de 2025 (los mismos de la Fase 4):

1. NB censurada (src/models/censored_nb.py) ajustada con las semanas anteriores al origen. Da
   la demanda imputada de las semanas agotadas y es también un modelo de pronóstico en sí
   ("nb_estructural"), con clima normal y el pronóstico archivado en h = 1.
2. LightGBM por cuantiles (P10, P50, P90), un modelo por horizonte y cuantil, global para las
   300 tiendas. El objetivo se divide por el nivel de la tienda (media de 13 semanas + 1) y la
   predicción se multiplica de vuelta. Dos variantes:
   - "lgbm_venta": aprende de la venta observada (como cualquier empresa).
   - "lgbm_demanda": aprende de la demanda imputada por la NB censurada (corrección de agotados).
3. Calibración conformal por cuantiles (CQR, Romano et al. 2019): el modelo se entrena con las
   semanas objetivo hasta 26 semanas antes del origen; las 26 siguientes, ya observadas, dan los
   puntajes E = max(P10 - y, y - P90) por horizonte; el rango final es
   [P10 - Q, P90 + Q] con Q el cuantil (1 - α)(1 + 1/n) de E. Los modelos con sufijo "_cqr"
   son los calibrados; sin sufijo, los crudos.

Los hiperparámetros están fijos de antemano (config/models.yaml) y no se ajustaron mirando 2025.
Salidas: outputs/quantile/forecasts.parquet (no se sube), metrics.csv, nb_coefs.csv.
"""

from __future__ import annotations

import sys
import time
import warnings

import numpy as np
import pandas as pd

from src.config import ROOT, config_hash, load_config
from src.evaluation.rolling import rolling_origins
from src.models.baselines import load_generator_hash, metrics_table
from src.models.censored_nb import fit_censored_nb
from src.models.features import (
    NEAR_H,
    build_panel,
    feature_columns,
    load_sales,
    past_covariates,
    week_table,
)

OUT = ROOT / "outputs" / "quantile"
QS = (0.1, 0.5, 0.9)


def lgbm_params(cfg: dict, tau: float, seed: int) -> dict:
    p = dict(cfg["lightgbm"])
    p.update(objective="quantile", alpha=tau, seed=seed, verbose=-1, deterministic=True)
    return p


def fit_predict(train: pd.DataFrame, target: str, pred: list[pd.DataFrame], feats, params):
    """Entrena P10, P50 y P90 y devuelve, para cada DataFrame de pred, un arreglo (n, 3).

    Usa la API nativa de LightGBM: la envoltura de scikit-learn falló de forma intermitente al
    detectar scikit-learn en Windows.
    """
    import lightgbm as lgb

    y = train[target].to_numpy() / train["level"].to_numpy()
    outs = [np.zeros((len(p), 3)) for p in pred]
    for j, tau in enumerate(QS):
        prm = params(tau)
        rounds = prm.pop("n_estimators")
        data = lgb.Dataset(train[feats], y, free_raw_data=False)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            booster = lgb.train(prm, data, num_boost_round=rounds)
        for p, o in zip(pred, outs, strict=True):
            o[:, j] = booster.predict(p[feats]) * p["level"].to_numpy()
    for o in outs:  # cuantiles ordenados y no negativos
        o.sort(axis=1)
        np.clip(o, 0, None, out=o)
    return outs


def cqr_shift(cal_q: np.ndarray, cal_y: np.ndarray, coverage: float) -> float:
    """Q de la calibración conformal por cuantiles (Romano et al. 2019)."""
    e = np.maximum(cal_q[:, 0] - cal_y, cal_y - cal_q[:, 2])
    n = len(e)
    level = min(1.0, np.ceil((n + 1) * coverage) / n)
    return float(np.quantile(e, level, method="higher"))


def apply_shift(q: np.ndarray, shift: float) -> np.ndarray:
    """Ensancha (o estrecha) el rango P10-P90 en shift; el P50 no cambia."""
    out = q.copy()
    out[:, 0] = np.clip(q[:, 0] - shift, 0, None)
    out[:, 2] = q[:, 2] + shift
    return out


def cqr(cal_q: np.ndarray, cal_y: np.ndarray, test_q: np.ndarray, coverage: float) -> np.ndarray:
    """Ajuste conformal del rango P10-P90; el P50 no cambia."""
    return apply_shift(test_q, cqr_shift(cal_q, cal_y, coverage))


def future_design(X_past, cols, W, stype, t: int, h: int) -> np.ndarray:
    """Covariables de la NB para la semana t vista desde el origen t - h + 1 (sin fuga).

    El calendario de t se conoce de antemano y se toma de X_past. El clima observado se
    reemplaza por el pronóstico archivado (h = 1, desde 2024) o por el clima normal. La final
    del Junior se apaga con h > 2 y el placebo, que nadie conoce de antemano, va en cero.
    """
    x = X_past[t].copy()
    use_fc = h == 1 and not np.isnan(W["heat_fc"].iloc[t])
    weather = {
        "heat_excess_obs": W["heat_fc" if use_fc else "heat_clim"].iloc[t],
        "rain_obs": W["rain_fc" if use_fc else "rain_clim"].iloc[t],
    }
    for i, c in enumerate(cols):
        base, _, inter = c.partition(":")
        mask = (stype == inter).astype(float) if inter else 1.0
        if base in weather:
            x[:, i] = weather[base] * mask
        elif base == "junior_final" and h > NEAR_H:
            x[:, i] = 0.0
        elif base == "placebo":
            x[:, i] = 0.0
    return x


def run(origin_idx: list[int] | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """origin_idx: subconjunto de los 12 orígenes (análisis de sensibilidad, Fase 7)."""
    cfg, mcfg = load_config("experiment"), load_config("models")
    horizons, cov = cfg["horizons"], cfg["calibration"]["nominal_coverage"]
    stores, m = load_sales()
    weeks = m["weeks"]
    W = week_table(weeks)
    X_past, cols = past_covariates(weeks, stores)
    stype = stores["store_type"].to_numpy()
    panel = build_panel(horizons, weather="forecast")
    feats = feature_columns(panel)
    origins = rolling_origins(weeks, cfg)
    seed = cfg["seed"]
    cal_weeks = mcfg["conformal"]["calibration_weeks"]
    rows, coefs, cal_out = [], [], []
    for k, origin in enumerate(origins):
        if origin_idx is not None and k not in origin_idx:
            continue
        t0 = time.time()
        o = weeks.get_loc(origin)
        # 1. NB censurada con semanas < origen
        nb, y_imp = fit_censored_nb(
            m["sales"][:o], m["inventory"][:o], m["stockout_flag"][:o], X_past[:o], cols, stype,
            max_iter=mcfg["censored_nb"]["max_iter"], tol=mcfg["censored_nb"]["tol"],
        )  # fmt: skip
        coefs.append(pd.DataFrame({"origin": origin, "variable": cols, "coef": nb.coef}))
        grid = pd.MultiIndex.from_product([range(o), range(len(stores))])
        imp = pd.Series(y_imp.ravel(), index=grid)
        panel_o = panel[panel["t_idx"] < o + max(horizons)]
        known = panel_o["t_idx"] < o
        dem = np.full(len(panel_o), np.nan)
        kp = panel_o[known]
        idx = pd.MultiIndex.from_arrays([kp["t_idx"], kp["store_idx"]])
        dem[known.to_numpy()] = imp.reindex(idx).to_numpy()
        panel_o = panel_o.assign(demand_imputed=dem)
        for h in horizons:
            ph = panel_o[panel_o["horizon"] == h]
            fit_rows = ph[ph["t_idx"] < o - cal_weeks]
            cal_rows = ph[(ph["t_idx"] >= o - cal_weeks) & (ph["t_idx"] < o)]
            test = ph[ph["t_idx"] == o + h - 1]
            base = {
                "level": "tienda",
                "series_id": test["store_id"].to_numpy(),
                "origin": origin,
                "horizon": h,
                "week_start": test["week_start"].to_numpy(),
                "y_obs": test["sales"].to_numpy(float),
                "y_true": test["demand_true"].to_numpy(float),
            }
            for name, target in (("lgbm_venta", "sales"), ("lgbm_demanda", "demand_imputed")):
                run_seed = seed + 1000 * k + h
                cal_q, test_q = fit_predict(
                    fit_rows, target, [cal_rows, test], feats,
                    lambda tau, s=run_seed: lgbm_params(mcfg, tau, s),
                )  # fmt: skip
                cal_y = cal_rows[target].to_numpy(float)
                shift = cqr_shift(cal_q, cal_y, cov)
                adj = apply_shift(test_q, shift)
                # Pronósticos de las semanas de calibración con el mismo ajuste conformal: la
                # Fase 6 los usa para saber cómo fallan juntas las tiendas (cópula empírica).
                cal_adj = apply_shift(cal_q, shift)
                cal_out.append(pd.DataFrame({
                    "origin": origin, "horizon": h, "model": name + "_cqr",
                    "store_id": cal_rows["store_id"].to_numpy(),
                    "week_start": cal_rows["week_start"].to_numpy(),
                    "q10": cal_adj[:, 0], "q50": cal_adj[:, 1], "q90": cal_adj[:, 2],
                    "y_obs": cal_rows["sales"].to_numpy(float),
                    "y_target": cal_y,
                }))  # fmt: skip
                for suffix, q in (("", test_q), ("_cqr", adj)):
                    qd = {"q10": q[:, 0], "q50": q[:, 1], "q90": q[:, 2]}
                    rows.append(pd.DataFrame({**base, "model": name + suffix, **qd}))
            # NB estructural: cuantiles de la NB con covariables futuras sin fuga
            t = o + h - 1
            x = future_design(X_past, cols, W, stype, t, h)
            q10, q50, q90 = nb.quantiles(x[None, :, :])
            rows.append(pd.DataFrame({**base, "model": "nb_estructural",
                                      "q10": q10[0], "q50": q50[0], "q90": q90[0]}))  # fmt: skip
        print(f"origen {k + 1:2d}/12 {origin.date()}  {time.time() - t0:6.1f} s", flush=True)
    fc = pd.concat(rows, ignore_index=True)
    return fc, pd.concat(coefs, ignore_index=True), pd.concat(cal_out, ignore_index=True)


def write_outputs(fc: pd.DataFrame) -> pd.DataFrame:
    m = metrics_table(fc)
    m.to_csv(OUT / "metrics.csv", index=False, float_format="%.6f", lineterminator="\n")
    exp = ROOT / "outputs" / "experiments.csv"
    prev = pd.read_csv(exp)
    prev = prev[~prev["run_id"].astype(str).str.startswith("fase5-")]
    logs = []
    for h in ("1-8", "1-4"):
        sel = (m["level"] == "tienda") & (m["horizons"] == h) & (m["target"] == "venta_observada")
        r = m[sel]
        logs.append(pd.DataFrame({
            "run_id": [f"fase5-{x}-h{h}" for x in r["model"]],
            "date": pd.Timestamp.now().strftime("%Y-%m-%d"),
            "phase": 5,
            "model": r["model"].to_numpy(),
            "params": "config/models.yaml",
            "data_version": load_generator_hash(),
            "config_hash": config_hash("experiment"),
            "metric": f"pinball_tienda_h{h}",
            "value": r["pinball"].round(4).to_numpy(),
            "notes": "venta observada; 12 orígenes de 2025",
        }))  # fmt: skip
    pd.concat([prev, *logs], ignore_index=True).to_csv(exp, index=False, lineterminator="\n")
    return m


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    if "--metrics-only" in sys.argv:
        fc = pd.read_parquet(OUT / "forecasts.parquet")
    else:
        fc, coefs, cal = run()
        fc.to_parquet(OUT / "forecasts.parquet", index=False)
        cal.to_parquet(OUT / "calibration_forecasts.parquet", index=False)
        coefs.to_csv(OUT / "nb_coefs.csv", index=False, float_format="%.6f", lineterminator="\n")
    m = write_outputs(fc)
    print(f"listo en {time.time() - t0:.0f} s")
    sel = (m["level"] == "tienda") & (m["target"] == "venta_observada")
    print(m[sel & (m["horizons"] == "1-8")].sort_values("pinball")
          [["model", "pinball", "wape", "coverage_80", "bias"]].to_string())  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
