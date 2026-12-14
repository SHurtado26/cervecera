"""Clima observado y pronosticado para Barranquilla, en tablas diarias.

- Observado: ERA5 diario (temperatura máxima, media y precipitación).
- Pronosticado: para cada día y cada anticipación N=1..7 días, la temperatura máxima y la
  lluvia total que el modelo pronosticaba N días antes, agregando las 24 horas locales.

Más allá de 7 días no hay pronóstico archivado. Para horizontes de 2 o más semanas, lo
honesto es usar la climatología (promedio histórico de esa semana del año); ver
`climatology_by_week`.
"""

from __future__ import annotations

import json

import pandas as pd

from src.config import ROOT

WEATHER_RAW = ROOT / "data" / "raw" / "weather"
LEADS = range(1, 8)


def load_observed_daily() -> pd.DataFrame:
    raw = json.loads((WEATHER_RAW / "openmeteo_era5_daily.json").read_text(encoding="utf-8"))
    d = raw["daily"]
    return pd.DataFrame(
        {
            "date": pd.to_datetime(d["time"]),
            "tmax_c": d["temperature_2m_max"],
            "tmean_c": d["temperature_2m_mean"],
            "precip_mm": d["precipitation_sum"],
        }
    ).dropna()


def load_forecast_daily() -> pd.DataFrame:
    """Formato largo: date, lead_days, tmax_fc_c, precip_fc_mm.

    Un día solo se conserva si sus 24 horas tienen pronóstico (si faltan horas, el máximo y
    la suma estarían sesgados).
    """
    raw = json.loads(
        (WEATHER_RAW / "openmeteo_previous_runs_hourly.json").read_text(encoding="utf-8")
    )
    h = pd.DataFrame(raw["hourly"])
    h["date"] = pd.to_datetime(h["time"]).dt.normalize()
    frames = []
    for n in LEADS:
        t, p = f"temperature_2m_previous_day{n}", f"precipitation_previous_day{n}"
        g = h.groupby("date").agg(
            tmax_fc_c=(t, "max"),
            precip_fc_mm=(p, "sum"),
            hours_t=(t, "count"),
            hours_p=(p, "count"),
        )
        g = g[(g["hours_t"] == 24) & (g["hours_p"] == 24)].drop(columns=["hours_t", "hours_p"])
        g["lead_days"] = n
        frames.append(g.reset_index())
    return pd.concat(frames, ignore_index=True)


def climatology_by_week(observed: pd.DataFrame, before: pd.Timestamp) -> pd.DataFrame:
    """Promedio por semana ISO usando solo días anteriores a `before` (sin fuga de datos)."""
    past = observed[observed["date"] < before].copy()
    past["iso_week"] = past["date"].dt.isocalendar().week.astype(int)
    return past.groupby("iso_week")[["tmax_c", "precip_mm"]].mean()
