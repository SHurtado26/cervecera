"""Construye las tablas exógenas diaria y semanal. Uso: python -m src.features.exogenous

Salidas en data/processed/:
- exog_daily.parquet          clima observado + calendario, una fila por día
- exog_weekly.parquet         agregado por semana (lunes a domingo), solo semanas completas
- weather_forecast_weekly.parquet  pronóstico archivado a 1 semana (desde 2024)
- carnaval_dates.csv          fechas usadas por año y su origen
- dane_emc_alcohol_monthly.parquet índice DANE de ventas reales de bebidas alcohólicas y tabaco
"""

from __future__ import annotations

import sys

import openpyxl
import pandas as pd

from src.config import ROOT, load_config
from src.features.calendar import build_daily_calendar, carnaval_table
from src.features.geography import LOCALIDADES
from src.features.weather import load_forecast_daily, load_observed_daily

PROCESSED = ROOT / "data" / "processed"
DANE_FILE = ROOT / "data" / "raw" / "dane" / "anex-EMC-SeriesIndiceEmpalmados-sep2026.xlsx"
DANE_COLUMN_PREFIX = "2. Bebidas alcohólicas"

ZONES = sorted(LOCALIDADES.values())

MONTHS_ES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip


def _effects_cfg() -> dict:
    return load_config("generator")["effects"]


def build_daily() -> pd.DataFrame:
    obs = load_observed_daily()
    cal = build_daily_calendar(obs["date"].min().date(), obs["date"].max().date())
    return obs.merge(cal, on="date", how="left", validate="one_to_one")


def build_weekly(daily: pd.DataFrame) -> pd.DataFrame:
    eff = _effects_cfg()
    threshold = eff["heat"]["threshold_c"]
    rainy_mm = eff["rain"]["rainy_week_mm"]

    d = daily.copy()
    d["week_start"] = d["date"] - pd.to_timedelta(d["date"].dt.day_of_week, unit="D")
    # El puente se asigna a la semana que contiene su sábado: es cuando la tienda vende
    # y se reabastece para el fin de semana largo.
    d["bridge_saturday"] = d["bridge_day"] & (d["date"].dt.day_of_week == 5)
    d["december_day"] = d["date"].dt.month == 12
    w = d.groupby("week_start").agg(
        n_days=("date", "count"),
        tmax_mean_c=("tmax_c", "mean"),
        tmean_mean_c=("tmean_c", "mean"),
        precip_mm_week=("precip_mm", "sum"),
        holiday_days=("holiday", "sum"),
        bridge_saturdays=("bridge_saturday", "sum"),
        carnaval_days=("carnaval_day", "sum"),
        quincena_days=("quincena_day", "sum"),
        december_days=("december_day", "sum"),
        colombia_matches=("colombia_match", "sum"),
        colombia_official_matches=("colombia_official_match", "sum"),
        junior_matches=("junior_match", "sum"),
        junior_finals=("junior_final", "sum"),
        junior_playoffs=("junior_playoff", "sum"),
    )
    w = w[w["n_days"] == 7].drop(columns="n_days").reset_index()
    w["heat_excess_c"] = (w["tmax_mean_c"] - threshold).clip(lower=0)
    w["rainy_week"] = w["precip_mm_week"] >= rainy_mm
    w["holiday_week"] = w["holiday_days"] > 0
    w["bridge_week"] = w["bridge_saturdays"] > 0
    w["carnaval_week"] = w["carnaval_days"] > 0
    # Semana previa: la siguiente tiene Carnaval y esta no.
    nxt = w["carnaval_week"].shift(-1, fill_value=False)
    w["pre_carnaval_week"] = nxt & ~w["carnaval_week"]
    w["quincena_week"] = w["quincena_days"] > 0
    # Temporada decembrina: la semana tiene al menos 4 de sus 7 días en diciembre (D22).
    w["december_week"] = w["december_days"] >= 4
    w["match_week"] = w["colombia_matches"] > 0
    w["official_match_week"] = w["colombia_official_matches"] > 0
    w["junior_match_week"] = w["junior_matches"] > 0
    w["junior_final_week"] = w["junior_finals"] > 0
    w["junior_playoff_week"] = w["junior_playoffs"] > 0
    # Partido del Junior de local: una columna por localidad (la del estadio).
    home = d[d["junior_home_zone"] != ""].groupby(["week_start", "junior_home_zone"]).size()
    for zone in ZONES:
        weeks = home.xs(zone, level=1).index if zone in home.index.get_level_values(1) else []
        w[f"junior_home_{zone}"] = w["week_start"].isin(weeks)
    w["junior_home_week"] = w[[f"junior_home_{z}" for z in ZONES]].any(axis=1)
    w["iso_week"] = w["week_start"].dt.isocalendar().week.astype(int)
    w["year"] = w["week_start"].dt.year
    return w


def build_forecast_weekly() -> pd.DataFrame:
    """Pronóstico de la semana siguiente hecho el domingo anterior (origen).

    El lunes se pronosticó con 1 día de anticipación, el martes con 2... el domingo con 7.
    Una semana solo se incluye si los 7 días tienen pronóstico completo.
    """
    fc = load_forecast_daily()
    fc["week_start"] = fc["date"] - pd.to_timedelta(fc["date"].dt.day_of_week, unit="D")
    fc = fc[fc["lead_days"] == fc["date"].dt.day_of_week + 1]
    w = fc.groupby("week_start").agg(
        n_days=("date", "count"),
        tmax_mean_fc_c=("tmax_fc_c", "mean"),
        precip_mm_week_fc=("precip_fc_mm", "sum"),
    )
    return w[w["n_days"] == 7].drop(columns="n_days").reset_index()


def parse_dane_alcohol() -> pd.DataFrame:
    wb = openpyxl.load_workbook(DANE_FILE, read_only=True, data_only=True)
    rows = list(wb["1.2"].iter_rows(values_only=True))
    hdr_idx = next(i for i, r in enumerate(rows) if r and "Mes" in [str(c).strip() for c in r])
    hdr = [str(c).strip() if c is not None else "" for c in rows[hdr_idx]]
    col = next(j for j, h in enumerate(hdr) if h.startswith(DANE_COLUMN_PREFIX))
    year_col, month_col = hdr.index("Año"), hdr.index("Mes")

    out, year = [], None
    for r in rows[hdr_idx + 1 :]:
        # Las filas de datos tienen el año solo en enero; en el resto la celda viene vacía
        # y las columnas pueden estar corridas. Se ubica el mes por su nombre.
        cells = [c for c in r]
        month_pos = next(
            (
                j
                for j, c in enumerate(cells)
                if isinstance(c, str) and c.strip().lower() in MONTHS_ES
            ),
            None,
        )
        if month_pos is None:
            continue
        shift = month_pos - month_col
        y = cells[year_col + shift] if 0 <= year_col + shift < len(cells) else None
        if y not in (None, ""):
            year = int(str(y).strip()[:4])
        value = cells[col + shift]
        if year is None or value is None:
            continue
        month = MONTHS_ES[cells[month_pos].strip().lower()]
        out.append(
            {"month": pd.Timestamp(year=year, month=month, day=1), "index_real": float(value)}
        )
    df = pd.DataFrame(out)
    if df["month"].duplicated().any():
        raise ValueError("meses duplicados al leer el anexo del DANE")
    return df


def main() -> int:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    daily = build_daily()
    daily.to_parquet(PROCESSED / "exog_daily.parquet", index=False)

    weekly = build_weekly(daily)
    weekly.to_parquet(PROCESSED / "exog_weekly.parquet", index=False)

    fcw = build_forecast_weekly()
    fcw.to_parquet(PROCESSED / "weather_forecast_weekly.parquet", index=False)

    years = range(daily["date"].dt.year.min(), daily["date"].dt.year.max() + 1)
    carnaval_table(years).to_csv(PROCESSED / "carnaval_dates.csv", index=False)

    dane = parse_dane_alcohol()
    dane.to_parquet(PROCESSED / "dane_emc_alcohol_monthly.parquet", index=False)

    d0, d1 = daily["date"].min().date(), daily["date"].max().date()
    m0, m1 = dane["month"].min(), dane["month"].max()
    print(f"exog_daily: {len(daily)} días ({d0} a {d1})")
    print(f"exog_weekly: {len(weekly)} semanas")
    print(f"weather_forecast_weekly: {len(fcw)} semanas")
    print(f"dane_emc_alcohol_monthly: {len(dane)} meses ({m0:%Y-%m} a {m1:%Y-%m})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
