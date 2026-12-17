"""¿Cuánto cuesta usar el pronóstico del clima en vez del clima observado? (Fase 7, hipótesis H7)

Pronóstico a una semana (h = 1, el único horizonte con pronóstico archivado) del modelo
LightGBM de venta, en todas las semanas con pronóstico disponible (2024-01-22 a 2025-12-29).
Tres versiones del mismo modelo, que solo cambian las variables de clima de la semana pronosticada:

- observado: el clima que de verdad hizo (cota superior: nadie lo conoce de antemano);
- pronóstico: normal climatológica + pronóstico archivado de Open-Meteo (lo que se usa);
- solo normal: normal climatológica, sin pronóstico (qué aporta el pronóstico).

El modelo se reentrena cada 4 semanas con los mismos hiperparámetros y semillas de la Fase 5 y
pronostica las 4 semanas siguientes, cada una con los datos hasta la semana anterior. Como en
la Fase 5, se entrena con semanas objetivo anteriores a origen - 26.

Uso: python -m src.evaluation.weather_value   -> outputs/validation/weather_value.csv
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd

from src.config import ROOT, load_config
from src.models.features import build_panel, feature_columns
from src.models.quantile import fit_predict, lgbm_params

FC_START = pd.Timestamp("2024-01-22")
QS = (0.1, 0.5, 0.9)
FC_COLS = ["tmax_fc_anom", "heat_fc", "rain_fc"]


def panels() -> dict[str, pd.DataFrame]:
    fc = build_panel([1], weather="forecast")
    obs = build_panel([1], weather="observed")
    clim = fc.assign(**{c: np.nan for c in FC_COLS})
    return {"observado": obs, "pronostico": fc, "solo_normal": clim}


def run() -> pd.DataFrame:
    cfg, mcfg = load_config("experiment"), load_config("models")
    cal_weeks = mcfg["conformal"]["calibration_weeks"]
    ps = panels()
    weeks = np.sort(ps["pronostico"]["week_start"].unique())
    t_start = int(np.searchsorted(weeks, np.datetime64(FC_START)))
    t_end = len(weeks)
    out = []
    for k, o in enumerate(range(t_start, t_end, 4)):
        t0 = time.time()
        for name, p in ps.items():
            feats = feature_columns(p)
            train = p[p["t_idx"] < o - cal_weeks]
            test = p[p["t_idx"].between(o, min(o + 3, t_end - 1))]
            seed = cfg["seed"] + 7 * k
            (q,) = fit_predict(
                train, "sales", [test], feats, lambda tau, s=seed: lgbm_params(mcfg, tau, s)
            )
            out.append(pd.DataFrame({
                "variant": name, "store_id": test["store_id"].to_numpy(),
                "week_start": test["week_start"].to_numpy(),
                "q10": q[:, 0], "q50": q[:, 1], "q90": q[:, 2],
                "y_obs": test["sales"].to_numpy(float),
            }))  # fmt: skip
        print(
            f"bloque {k + 1} {pd.Timestamp(weeks[o]).date()}  {time.time() - t0:5.1f} s", flush=True
        )
    return pd.concat(out, ignore_index=True)


def summary(fc: pd.DataFrame) -> pd.DataFrame:
    from src.evaluation.metrics import mean_pinball, wape

    rows = []
    for v, g in fc.groupby("variant"):
        y = g["y_obs"].to_numpy()
        q = g[["q10", "q50", "q90"]].to_numpy()
        rows.append({"variant": v, "semanas": g["week_start"].nunique(),
                     "wape_p50": wape(y, q[:, 1]),
                     "pinball": mean_pinball(y, dict(zip(QS, q.T, strict=True)))})  # fmt: skip
    return pd.DataFrame(rows)


def main() -> int:
    out_dir = ROOT / "outputs" / "validation"
    out_dir.mkdir(parents=True, exist_ok=True)
    fc = run()
    fc.to_parquet(out_dir / "weather_value_forecasts.parquet", index=False)
    s = summary(fc)
    s.to_csv(out_dir / "weather_value.csv", index=False, float_format="%.6f", lineterminator="\n")
    print(s.to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
