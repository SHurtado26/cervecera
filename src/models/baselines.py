"""Modelos base (Fase 4). Uso: python -m src.models.baselines

Son la vara contra la que se mide todo lo demás (PREREGISTRO.md). Todos ven solo semanas
anteriores al origen y entregan P10, P50 y P90.

Modelos simples (vectorizados, por serie):
- naive: la venta de la semana anterior al origen.
- ma4: media de las 4 semanas anteriores al origen. Es la práctica actual de reposición del
  mundo sintético (el inventario se pide con esta media), así que es la línea de negocio.
- seasonal_naive: la venta de la misma semana del año anterior (t - 52).
- seasonal_mean: media de la misma semana en los 3 años anteriores (t - 52, t - 104, t - 156).
  Para estos cuatro, P10 y P90 salen de los cuantiles empíricos de sus propios errores en las
  104 semanas anteriores al origen, por serie y horizonte. P50 es el pronóstico del método.

Modelos estadísticos (statsforecast):
- AutoETS y AutoTheta con estacionalidad de 52 semanas, en todos los niveles. P10 y P90 son
  el intervalo del 80 % del propio modelo. AutoETS por tienda es lo lento: la corrida
  completa del 2026-12-14 tardó 13,8 horas en un portátil (4 procesos); AutoTheta, 14 minutos.
- AutoARIMA con estacionalidad de 52 semanas quedó fuera: con 52 rezagos estacionales se
  queda sin memoria («bad allocation») aun con 30 series (D38).
  Se puede pedir explícitamente con `auto_arima`.

Niveles: tienda (300), localidad (5) y ciudad (1); localidad y ciudad suman las ventas.
Se evalúa contra la venta observada y, como el dato es sintético, también contra la demanda
verdadera.

Salidas: outputs/baselines/forecasts.parquet (no se sube) y outputs/baselines/metrics.csv.
"""

from __future__ import annotations

import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

from src.config import ROOT, config_hash, load_config
from src.evaluation.metrics import summarize
from src.evaluation.rolling import rolling_origins

SYNTHETIC = ROOT / "data" / "synthetic"
OUT = ROOT / "outputs" / "baselines"
SIMPLE = ("naive", "ma4", "seasonal_naive", "seasonal_mean")
RESID_WEEKS = 104


# ---------------------------------------------------------------- datos
def load_panels() -> dict[str, tuple[pd.DataFrame, pd.DataFrame]]:
    """Por nivel: (venta observada, demanda verdadera) en formato ancho semanas × series."""
    stores = pd.read_parquet(SYNTHETIC / "stores.parquet")[["store_id", "zone_id"]]
    s = pd.read_parquet(SYNTHETIC / "sales_observed.parquet")
    d = pd.read_parquet(SYNTHETIC / "demand_true.parquet")
    df = s.merge(d[["store_id", "week_start", "demand"]], on=["store_id", "week_start"]).merge(
        stores, on="store_id"
    )
    out = {}
    for level, key in (("tienda", "store_id"), ("localidad", "zone_id"), ("ciudad", None)):
        g = df.assign(city="barranquilla") if key is None else df
        k = key or "city"
        obs = g.pivot_table(index="week_start", columns=k, values="sales", aggfunc="sum")
        true = g.pivot_table(index="week_start", columns=k, values="demand", aggfunc="sum")
        out[level] = (obs.sort_index(), true.sort_index())
    return out


# ---------------------------------------------------------------- modelos simples
def simple_point(y: np.ndarray, method: str, t: int, h: int) -> np.ndarray:
    """Pronóstico para la fila t con origen t - h + 1 (solo usa filas < origen). NaN si falta."""
    o = t - h + 1
    n = y.shape[1]
    if method == "naive":
        return y[o - 1] if o >= 1 else np.full(n, np.nan)
    if method == "ma4":
        return y[o - 4 : o].mean(axis=0) if o >= 4 else np.full(n, np.nan)
    if method == "seasonal_naive":
        return y[t - 52] if t - 52 >= 0 and t - 52 < o else np.full(n, np.nan)
    if method == "seasonal_mean":
        lags = [t - k for k in (52, 104, 156) if 0 <= t - k < o]
        return y[lags].mean(axis=0) if lags else np.full(n, np.nan)
    raise ValueError(method)


def simple_forecast(y: np.ndarray, method: str, o: int, horizons: list[int]):
    """P10, P50 y P90 por horizonte para el origen o: arreglos (H, series)."""
    q10, q50, q90 = [], [], []
    for h in horizons:
        t = o + h - 1
        p = simple_point(y, method, t, h)
        # Errores del mismo método y horizonte en semanas ya observadas antes del origen.
        resid = []
        for tt in range(max(0, o - RESID_WEEKS), o):
            if tt - h + 1 < 1:
                continue
            pp = simple_point(y, method, tt, h)
            resid.append(y[tt] - pp)
        r = np.array(resid)
        lo, hi = np.nanquantile(r, 0.1, axis=0), np.nanquantile(r, 0.9, axis=0)
        q50.append(np.clip(p, 0, None))
        q10.append(np.clip(p + lo, 0, None))
        q90.append(np.clip(p + hi, 0, None))
    return np.array(q10), np.array(q50), np.array(q90)


# ---------------------------------------------------------------- statsforecast
def stats_forecast(obs: pd.DataFrame, origin_idx: int, model_name: str, max_h: int):
    from statsforecast import StatsForecast
    from statsforecast.models import AutoARIMA, AutoETS, AutoTheta

    models = {
        "auto_ets": AutoETS(season_length=52, alias="m"),
        "auto_theta": AutoTheta(season_length=52, alias="m"),
        "auto_arima": AutoARIMA(season_length=52, alias="m"),
    }
    train = obs.iloc[:origin_idx]
    long = train.reset_index().melt(id_vars="week_start", var_name="unique_id", value_name="y")
    long = long.rename(columns={"week_start": "ds"})[["unique_id", "ds", "y"]]
    # En Windows cada proceso recompila el modelo: con pocas series sale más caro paralelizar.
    # Más de 4 procesos agotó la memoria en un portátil de 16 GB.
    jobs = min(4, os.cpu_count() or 1) if train.shape[1] >= 50 else 1
    sf = StatsForecast(models=[models[model_name]], freq="W-MON", n_jobs=jobs)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        f = sf.forecast(df=long, h=max_h, level=[80])
    f = f.reset_index() if "unique_id" not in f.columns else f
    f = f.set_index(["unique_id", "ds"])
    cols = [str(c) for c in obs.columns]
    shape = (max_h, len(cols))

    def grid(col):
        m = f[col].unstack("unique_id").reindex(columns=cols).to_numpy()
        return np.clip(m.reshape(shape), 0, None)

    return grid("m-lo-80"), grid("m"), grid("m-hi-80")


# ---------------------------------------------------------------- orquestación
def run(
    levels_models: dict[str, list[str]] | None = None, origin_idx: list[int] | None = None
) -> pd.DataFrame:
    cfg = load_config("experiment")
    horizons, max_h = cfg["horizons"], max(cfg["horizons"])
    panels = load_panels()
    levels_models = levels_models or {
        "tienda": [*SIMPLE, "auto_ets", "auto_theta"],
        "localidad": [*SIMPLE, "auto_ets", "auto_theta"],
        "ciudad": [*SIMPLE, "auto_ets", "auto_theta"],
    }
    rows = []
    for level, models in levels_models.items():
        obs, true = panels[level]
        weeks = obs.index
        origins = rolling_origins(weeks, cfg)
        if origin_idx is not None:  # análisis de sensibilidad (Fase 7)
            origins = [origins[i] for i in origin_idx]
        y = obs.to_numpy(float)
        for model in models:
            t0 = time.time()
            for origin in origins:
                o = weeks.get_loc(origin)
                if model in SIMPLE:
                    q10, q50, q90 = simple_forecast(y, model, o, horizons)
                else:
                    q10, q50, q90 = stats_forecast(obs, o, model, max_h)
                for i, h in enumerate(horizons):
                    t = o + h - 1
                    rows.append(
                        pd.DataFrame(
                            {
                                "level": level,
                                "series_id": [str(c) for c in obs.columns],
                                "model": model,
                                "origin": origin,
                                "horizon": h,
                                "week_start": weeks[t],
                                "q10": q10[i],
                                "q50": q50[i],
                                "q90": q90[i],
                                "y_obs": obs.iloc[t].to_numpy(float),
                                "y_true": true.iloc[t].to_numpy(float),
                            }
                        )
                    )
            print(f"{level:9s} {model:15s} {time.time() - t0:7.1f} s", flush=True)
    return pd.concat(rows, ignore_index=True)


H_GROUPS = {"1-8": (1, 8), "1-4": (1, 4), "5-8": (5, 8)}
# Métrica principal: horizontes 1 a 8 (enmienda 1 del pre-registro, 2026-12-16).
# La original, horizontes 1 a 4, se sigue reportando.
MAIN_H, ORIGINAL_H = "1-8", "1-4"


def metrics_table(fc: pd.DataFrame) -> pd.DataFrame:
    """Métricas por nivel, modelo y grupo de horizontes, contra lo observado y la verdad."""
    out = []
    for name, (lo, hi) in H_GROUPS.items():
        sub = fc[fc["horizon"].between(lo, hi)]
        for (level, model), g in sub.groupby(["level", "model"]):
            for target, col in (("venta_observada", "y_obs"), ("demanda_verdadera", "y_true")):
                out.append({"level": level, "model": model, "horizons": name,
                            "target": target, **summarize(g, col)})  # fmt: skip
    return pd.DataFrame(out)


def write_metrics(fc: pd.DataFrame) -> pd.DataFrame:
    """Escribe metrics.csv y registra la métrica principal y la original en experiments.csv."""
    m = metrics_table(fc)
    m.to_csv(OUT / "metrics.csv", index=False, float_format="%.6f", lineterminator="\n")
    logs = []
    for h, tag in ((MAIN_H, "principal (enmienda 1)"), (ORIGINAL_H, "original del pre-registro")):
        sel = (m["level"] == "tienda") & (m["horizons"] == h) & (m["target"] == "venta_observada")
        rows = m[sel]
        logs.append(
            pd.DataFrame(
                {
                    "run_id": [f"fase4-{r.model}-h{h}" for r in rows.itertuples()],
                    "date": pd.Timestamp.now().strftime("%Y-%m-%d"),
                    "phase": 4,
                    "model": rows["model"].to_numpy(),
                    "params": "ver src/models/baselines.py",
                    "data_version": load_generator_hash(),
                    "config_hash": config_hash("experiment"),
                    "metric": f"pinball_tienda_h{h}",
                    "value": rows["pinball"].round(4).to_numpy(),
                    "notes": f"{tag}; venta observada; 12 orígenes de 2025",
                }
            )
        )
    exp = ROOT / "outputs" / "experiments.csv"
    prev = pd.read_csv(exp)
    prev = prev[~prev["run_id"].astype(str).str.startswith("fase4-")]
    out = pd.concat([prev, *logs], ignore_index=True) if len(prev) else pd.concat(logs)
    out.to_csv(exp, index=False, lineterminator="\n")
    return m


def main() -> int:
    """`--metrics-only` recalcula las métricas desde forecasts.parquet sin reentrenar."""
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    if "--metrics-only" in sys.argv:
        fc = pd.read_parquet(OUT / "forecasts.parquet")
    else:
        fc = run()
        fc.to_parquet(OUT / "forecasts.parquet", index=False)
    m = write_metrics(fc)
    print(f"listo en {time.time() - t0:.0f} s")
    for h in (MAIN_H, ORIGINAL_H):
        r = m[(m["level"] == "tienda") & (m["horizons"] == h) & (m["target"] == "venta_observada")]
        print(f"horizontes {h}:")
        print(r.sort_values("pinball")[["model", "pinball", "wape", "coverage_80"]].to_string())
    return 0


def load_generator_hash() -> str:
    import json

    man = json.loads((SYNTHETIC / "generator_manifest.json").read_text(encoding="utf-8"))
    return man["data_hash"]


if __name__ == "__main__":
    sys.exit(main())
