"""Pruebas de la Fase 1: calendario, clima y datos públicos."""

import json
from datetime import date

import pandas as pd
import pytest

from src.config import ROOT
from src.features.calendar import build_daily_calendar, carnaval_dates_rule, carnaval_table
from src.features.exogenous import (
    build_daily,
    build_forecast_weekly,
    build_weekly,
    parse_dane_alcohol,
)
from src.features.provenance import sha256_of
from src.features.weather import climatology_by_week

RAW = ROOT / "data" / "raw"


# ---------- Carnaval ----------
@pytest.mark.parametrize(
    "year,start,end",
    [
        (2024, date(2024, 2, 10), date(2024, 2, 13)),
        (2025, date(2025, 3, 1), date(2025, 3, 4)),
        (2026, date(2026, 2, 14), date(2026, 2, 17)),
    ],
)
def test_carnaval_rule(year, start, end):
    assert carnaval_dates_rule(year) == (start, end)


def test_carnaval_exceptions_are_applied():
    t = carnaval_table(range(2020, 2024)).set_index("year")
    assert t.loc[2021, "status"] == "virtual"
    assert t.loc[2022, "start"] == date(2022, 3, 26)
    assert t.loc[2022, "origin"] == "manual_con_fuente"
    assert t.loc[2023, "origin"] == "regla_liturgica"


# ---------- Calendario diario ----------
@pytest.fixture(scope="module")
def cal():
    return build_daily_calendar(date(2024, 1, 1), date(2025, 12, 31)).set_index("date")


def test_emiliani_holiday_and_bridge(cal):
    # Reyes 2025 se trasladó al lunes 6 de enero: puente sábado 4 a lunes 6.
    assert cal.loc["2025-01-06", "holiday"]
    assert cal.loc["2025-01-04", "bridge_day"]
    assert cal.loc["2025-01-05", "bridge_day"]
    assert not cal.loc["2025-01-07", "bridge_day"]


def test_quincena(cal):
    assert cal.loc["2024-02-29", "quincena_day"]
    assert cal.loc["2024-02-15", "quincena_day"]
    assert not cal.loc["2024-02-28", "quincena_day"]


def test_virtual_carnaval_not_flagged():
    c = build_daily_calendar(date(2021, 1, 1), date(2021, 12, 31))
    assert c["carnaval_day"].sum() == 0


# ---------- Tablas semanales ----------
@pytest.fixture(scope="module")
def weekly():
    return build_weekly(build_daily())


def test_weekly_is_complete_and_monday_based(weekly):
    assert (weekly["week_start"].dt.day_of_week == 0).all()
    gaps = weekly["week_start"].diff().dropna().dt.days
    assert (gaps == 7).all(), "faltan semanas en la serie"
    key = ["tmax_mean_c", "precip_mm_week", "carnaval_week", "holiday_week", "quincena_week"]
    assert weekly[key].notna().all().all()


def test_carnaval_weeks_per_year(weekly):
    per_year = weekly.groupby("year")["carnaval_week"].sum()
    assert per_year.loc[2021] == 0
    # Sábado-domingo y lunes-martes caen en dos semanas lunes-domingo distintas.
    assert per_year.loc[[2019, 2023, 2024, 2025]].eq(2).all()
    assert weekly["pre_carnaval_week"].groupby(weekly["year"]).sum().loc[2025] == 1


def test_forecast_weekly_plausible():
    fc = build_forecast_weekly()
    assert (fc["week_start"].dt.day_of_week == 0).all()
    assert fc["week_start"].min() >= pd.Timestamp("2024-01-01")
    assert fc["tmax_mean_fc_c"].between(20, 45).all()
    assert (fc["precip_mm_week_fc"] >= 0).all()


def test_climatology_uses_only_past():
    obs = pd.DataFrame(
        {
            "date": pd.to_datetime(["2021-01-04", "2024-01-01", "2026-01-01"]),
            "tmax_c": [30.0, 32.0, 99.0],
            "precip_mm": [0.0, 0.0, 0.0],
        }
    )
    clim = climatology_by_week(obs, before=pd.Timestamp("2025-01-01"))
    assert clim.loc[1, "tmax_c"] == 31.0  # el 99 del futuro no entra


# ---------- DANE ----------
def test_dane_series_parsed():
    d = parse_dane_alcohol()
    assert d["month"].min() == pd.Timestamp("2013-01-01")
    assert len(d) == d["month"].nunique()
    expected = pd.date_range(d["month"].min(), d["month"].max(), freq="MS")
    assert (d["month"].values == expected.values).all()
    assert d.loc[0, "index_real"] == pytest.approx(52.886, abs=1e-3)  # valor de la hoja 1.2


# ---------- Procedencia ----------
RAW_FILES = [
    "weather/openmeteo_era5_daily.json",
    "weather/openmeteo_previous_runs_hourly.json",
    "dane/anex-EMC-SeriesIndiceEmpalmados-sep2026.xlsx",
    "calendar/international_results.csv",
    "geo/osm_localidades.json",
    "calendar/junior_matches.csv",
    "geo/osm_estadios.json",
]


@pytest.mark.parametrize("rel", RAW_FILES)
def test_raw_files_have_provenance(rel):
    path = RAW / rel
    meta = json.loads(path.with_name(path.name + ".meta.json").read_text(encoding="utf-8"))
    for key in ("url", "license", "downloaded_at_utc", "sha256"):
        assert meta.get(key), f"{rel}: falta {key}"
    assert meta["sha256"] == sha256_of(path), f"{rel} fue modificado después de descargarse"


# ---------- Geografía ----------
GHSL_TIF = ROOT / "data" / "external" / "ghsl"


def test_localidades_polygons():
    from src.features.geography import load_localidades

    polys = load_localidades()
    assert set(polys) == {
        "riomar", "norte_centro_historico", "suroccidente", "suroriente", "metropolitana",
    }  # fmt: skip
    for zone, poly in polys.items():
        assert poly.is_valid and poly.area > 0, zone
    # Las localidades no se solapan (tolerancia por bordes compartidos).
    zones = list(polys.values())
    for i in range(len(zones)):
        for j in range(i + 1, len(zones)):
            assert zones[i].intersection(zones[j]).area < 1e-6


@pytest.mark.skipif(
    not any(GHSL_TIF.glob("*.tif")), reason="GHSL no descargado (make download); no va en git"
)
def test_population_matches_census_order_of_magnitude():
    from src.features.geography import load_localidades, population_grid

    grid = population_grid(load_localidades())
    total = grid["pop"].sum()
    # Censo DANE 2018 ajustado: 1.206.319 (ASIS Barranquilla 2023, MinSalud). Margen ±15 %.
    assert 0.85 * 1_206_319 < total < 1.15 * 1_206_319
    assert grid["zone_id"].nunique() == 5


# ---------- partidos del Junior (ESPN, D35) ----------
def test_junior_known_league_finals_present():
    """Finales de liga del Junior verificadas en Wikipedia (temporadas 2019 y 2023 de la
    Categoría Primera A): 2019-I contra Pasto, 2019-II contra América, 2023-II contra Medellín."""
    m = pd.read_csv(ROOT / "data" / "raw" / "calendar" / "junior_matches.csv")
    finals = m[(m["competition"] == "liga") & (m["stage_class"] == "final")]
    got = {(d[:7], o) for d, o in zip(finals["date_local"], finals["opponent"], strict=True)}
    for month, rival in [
        ("2019-06", "Deportivo Pasto"),
        ("2019-12", "América de Cali"),
        ("2023-12", "Independiente Medellín"),
    ]:
        assert (month, rival) in got
    # «Finalización» es el nombre del torneo, no una final: no debe marcarse como final.
    assert not m.loc[m["stage"] == "Finalización", "stage_class"].eq("final").any()


def test_junior_home_matches_located_in_metropolitana():
    from src.features.calendar import stadium_zones

    assert stadium_zones()["Metropolitano Roberto Meléndez"] == "metropolitana"
    w = pd.read_parquet(ROOT / "data" / "processed" / "exog_weekly.parquet")
    assert (w["junior_home_week"] <= w["junior_match_week"]).all()
    assert (w["junior_final_week"] <= w["junior_match_week"]).all()
