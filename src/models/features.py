"""Variables del pronóstico (Fase 5) sin información posterior al origen.

Cada fila es (tienda, semana objetivo t, horizonte h). El origen es o = t - h + 1: la primera
semana que se pronostica. Todo lo que viene de ventas usa solo semanas < o. Lo que describe la
semana t es lo que se sabe de antemano:

- Calendario (festivos, Carnaval, quincena, diciembre, partidos de la Selección, partidos del
  Junior y si es local en la localidad de la tienda): se publica con meses de anticipación.
- Final y cuadrangulares del Junior: solo con h <= 2. Antes no se sabe si el Junior llega (D44).
- Clima: normal de esa semana del año (ERA5 1991-2018, todo anterior a los datos) y, solo con
  h = 1, el pronóstico archivado real de Open-Meteo, disponible desde 2024 (D44, decisión del
  autor). El clima observado de la semana t NUNCA entra aquí: solo en `past_covariates`, que
  describe semanas ya ocurridas (para la NB censurada) o en la variante de cota superior.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import ROOT, load_config

PROCESSED = ROOT / "data" / "processed"
SYNTHETIC = ROOT / "data" / "synthetic"

CLIMATE_YEARS = (1991, 2018)
MIN_HISTORY = 60  # semanas antes del origen para tener rezago de 52 semanas y medias móviles
KNOWN_FAR = ["carnaval", "pre_carnaval", "holiday", "quincena", "match", "december",
             "junior_match", "junior_home_own"]  # fmt: skip
KNOWN_NEAR = ["junior_final", "junior_playoff"]  # solo con h <= NEAR_H
NEAR_H = 2


def load_sales() -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    """Tiendas y matrices semanas × tiendas: venta, inventario, bandera de agotado y demanda."""
    stores = pd.read_parquet(SYNTHETIC / "stores.parquet").sort_values("store_id")
    s = pd.read_parquet(SYNTHETIC / "sales_observed.parquet")
    d = pd.read_parquet(SYNTHETIC / "demand_true.parquet")[["store_id", "week_start", "demand"]]
    s = s.merge(d, on=["store_id", "week_start"])
    mats = {}
    for col in ("sales", "inventory", "stockout_flag", "demand"):
        p = s.pivot(index="week_start", columns="store_id", values=col)
        mats[col] = p[stores["store_id"]].to_numpy(float)
    mats["weeks"] = p.index
    return stores.reset_index(drop=True), mats


def week_table(weeks: pd.DatetimeIndex) -> pd.DataFrame:
    """Calendario y clima de cada semana: lo conocido de antemano y lo observado."""
    gcfg = load_config("generator")["effects"]
    w = pd.read_parquet(PROCESSED / "exog_weekly.parquet")
    thr, rain_mm = gcfg["heat"]["threshold_c"], gcfg["rain"]["rainy_week_mm"]
    w["heat_excess_obs"] = (w["tmax_mean_c"] - thr).clip(lower=0)
    w["rain_obs"] = (w["precip_mm_week"] >= rain_mm).astype(float)
    wk = w["iso_week"].clip(upper=52)
    clim_rows = w["year"].between(*CLIMATE_YEARS)
    clim = (
        w[clim_rows]
        .assign(iso=wk[clim_rows])
        .groupby("iso")
        .agg(
            tmax_clim=("tmax_mean_c", "mean"),
            heat_clim=("heat_excess_obs", "mean"),
            rain_clim=("rain_obs", "mean"),
        )  # fmt: skip
    )
    w = w.assign(iso=wk).merge(clim, left_on="iso", right_index=True, how="left")
    fc = pd.read_parquet(PROCESSED / "weather_forecast_weekly.parquet")
    w = w.merge(fc, on="week_start", how="left")
    w["heat_fc"] = (w["tmax_mean_fc_c"] - thr).clip(lower=0)
    w["rain_fc"] = (
        (w["precip_mm_week_fc"] >= rain_mm).astype(float).where(w["precip_mm_week_fc"].notna())
    )
    out = pd.DataFrame({"week_start": w["week_start"]})
    out["carnaval"] = w["carnaval_week"].astype(float)
    out["pre_carnaval"] = w["pre_carnaval_week"].astype(float)
    out["holiday"] = (w["holiday_week"] | w["bridge_week"]).astype(float)
    out["quincena"] = w["quincena_week"].astype(float)
    out["match"] = w["official_match_week"].astype(float)
    out["december"] = w["december_week"].astype(float)
    out["junior_match"] = w["junior_match_week"].astype(float)
    out["junior_final"] = w["junior_final_week"].astype(float)
    out["junior_playoff"] = w["junior_playoff_week"].astype(float)
    for z in load_config("generator")["zones"]:
        out[f"junior_home_{z}"] = w[f"junior_home_{z}"].astype(float)
    doy = (w["week_start"] + pd.to_timedelta(3, unit="D")).dt.day_of_year
    for k in (1, 2):
        out[f"sin{k}"] = np.sin(2 * np.pi * k * doy / 365.25)
        out[f"cos{k}"] = np.cos(2 * np.pi * k * doy / 365.25)
    for c in ("tmax_clim", "heat_clim", "rain_clim", "tmax_mean_fc_c", "heat_fc", "rain_fc",
              "heat_excess_obs", "rain_obs", "tmax_mean_c"):  # fmt: skip
        out[c] = w[c].to_numpy()
    out = out.set_index("week_start").reindex(weeks)
    if out["carnaval"].isna().any():
        raise ValueError("faltan semanas en exog_weekly.parquet")
    return out


def build_panel(horizons: list[int], weather: str = "forecast") -> pd.DataFrame:
    """Panel largo (tienda, semana objetivo, horizonte) con variables y objetivos.

    weather = "forecast": normal + pronóstico archivado en h = 1 (lo realista).
    weather = "observed": clima observado de la semana t (cota superior, H7).
    """
    stores, m = load_sales()
    weeks = m["weeks"]
    W = week_table(weeks)
    y, flag = m["sales"], m["stockout_flag"]
    T, S = y.shape
    zone = stores["zone_id"].to_numpy()
    frames = []
    for h in horizons:
        t = np.arange(MIN_HISTORY + h - 1, T)
        o = t - h + 1

        def win(a, k, o=o):  # media de las k semanas anteriores al origen
            c = np.cumsum(np.vstack([np.zeros((1, S)), a]), axis=0)
            return (c[o] - c[o - k]) / k

        f = {
            "lag1": y[o - 1],
            "ma4": win(y, 4),
            "ma8": win(y, 8),
            "ma13": win(y, 13),
            "ma52": win(y, 52),
            "y52": y[t - 52],
            "y52_3": (y[t - 53] + y[t - 52] + y[t - 51]) / 3,
            "y104": np.where((t - 104 >= 0)[:, None], y[np.clip(t - 104, 0, None)], np.nan),
            "season_ratio": y[t - 52] / (win(y, 4, o - 52) + 1),
            "stockout_4": win(flag, 4),
            "stockout_13": win(flag, 13),
        }
        n = len(t)
        rows = {k: v.ravel() for k, v in f.items()}
        rows["store_idx"] = np.tile(np.arange(S), n)
        rows["t_idx"] = np.repeat(t, S)
        rows["horizon"] = h
        Wt = W.iloc[t]
        for c in KNOWN_FAR[:-1] + KNOWN_NEAR + ["sin1", "cos1", "sin2", "cos2"]:
            v = Wt[c].to_numpy()
            if c in KNOWN_NEAR and h > NEAR_H:
                v = np.zeros_like(v)
            rows[c] = np.repeat(v, S)
        home = np.stack([Wt[f"junior_home_{z}"].to_numpy() for z in zone], axis=1)
        rows["junior_home_own"] = home.ravel()
        if weather == "forecast":
            rows["tmax_clim"] = np.repeat(Wt["tmax_clim"].to_numpy(), S)
            rows["heat_clim"] = np.repeat(Wt["heat_clim"].to_numpy(), S)
            rows["rain_clim"] = np.repeat(Wt["rain_clim"].to_numpy(), S)
            fc_ok = h == 1
            for c, src in (("tmax_fc_anom", None), ("heat_fc", "heat_fc"), ("rain_fc", "rain_fc")):
                if not fc_ok:
                    v = np.full(n, np.nan)
                elif src is None:
                    v = (Wt["tmax_mean_fc_c"] - Wt["tmax_clim"]).to_numpy()
                else:
                    v = Wt[src].to_numpy()
                rows[c] = np.repeat(v, S)
        elif weather == "observed":
            rows["tmax_obs"] = np.repeat(Wt["tmax_mean_c"].to_numpy(), S)
            rows["heat_obs"] = np.repeat(Wt["heat_excess_obs"].to_numpy(), S)
            rows["rain_obs"] = np.repeat(Wt["rain_obs"].to_numpy(), S)
        else:
            raise ValueError(weather)
        rows["sales"] = y[t].ravel()
        rows["inventory"] = m["inventory"][t].ravel()
        rows["stockout_flag"] = flag[t].ravel()
        rows["demand_true"] = m["demand"][t].ravel()
        frames.append(pd.DataFrame(rows))
    p = pd.concat(frames, ignore_index=True)
    p["store_id"] = stores["store_id"].to_numpy()[p["store_idx"]]
    p["store_type"] = pd.Categorical(stores["store_type"].to_numpy()[p["store_idx"]])
    p["zone_id"] = pd.Categorical(zone[p["store_idx"]])
    p["week_start"] = weeks[p["t_idx"]]
    p["origin"] = weeks[p["t_idx"] - p["horizon"] + 1]
    p["level"] = p["ma13"] + 1.0  # escala de la tienda conocida en el origen
    return p


# Columnas que NO son variables del modelo (objetivos, identificadores, evaluación).
NON_FEATURES = {"store_idx", "t_idx", "horizon", "sales", "inventory", "stockout_flag",
                "demand_true", "store_id", "week_start", "origin", "level"}  # fmt: skip


def feature_columns(panel: pd.DataFrame) -> list[str]:
    return [c for c in panel.columns if c not in NON_FEATURES]


def past_covariates(weeks: pd.DatetimeIndex, stores: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    """Diseño de la NB censurada, para semanas ya ocurridas (clima observado).

    Arreglo (semanas, tiendas, k). Cada evento entra solo y multiplicado por estadero y por
    minimercado: el modelo no sabe qué tipos responden distinto, lo estima (D45).
    """
    W = week_table(weeks)
    years = (weeks - weeks[0]).days.to_numpy() / 365.25
    events = ["heat_excess_obs", "rain_obs", "carnaval", "pre_carnaval", "holiday", "quincena",
              "match", "december", "junior_match", "junior_final"]  # fmt: skip
    sig = pd.read_parquet(SYNTHETIC / "signals.parquet").set_index("week_start")
    placebo = sig["placebo_signal"].reindex(weeks).to_numpy()
    T, S = len(weeks), len(stores)
    zone = stores["zone_id"].to_numpy()
    stype = stores["store_type"].to_numpy()
    cols, mats = [], []

    def add(name, arr):
        cols.append(name)
        mats.append(np.broadcast_to(arr, (T, S)))

    for e in events:
        x = W[e].to_numpy()[:, None]
        add(e, x)
        add(f"{e}:estadero", x * (stype == "estadero"))
        add(f"{e}:minimercado", x * (stype == "minimercado"))
    home = np.stack([W[f"junior_home_{z}"].to_numpy() for z in zone], axis=1)
    add("junior_home_own", home)
    add("placebo", placebo[:, None])
    for c in ("sin1", "cos1", "sin2", "cos2"):
        add(c, W[c].to_numpy()[:, None])
    add("trend_years", years[:, None])
    return np.stack(mats, axis=2).astype(float), cols
