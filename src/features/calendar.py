"""Calendario diario de Barranquilla: festivos, puentes, Carnaval, quincenas y partidos.

Reglas:
- Festivos de Colombia con la librería `holidays` (incluye la Ley Emiliani, que traslada
  festivos al lunes).
- Puente: fin de semana largo por un festivo en lunes o viernes. Se marcan el sábado,
  el domingo y el festivo.
- Carnaval de Barranquilla: del sábado al martes anteriores al Miércoles de Ceniza
  (Ceniza = Pascua - 46 días). Las excepciones reales (2021 virtual, 2022 aplazado) se leen
  de data/raw/calendar/carnaval_exceptions.csv, con fuente por fila.
- Quincena: días 15 y último de cada mes (fechas habituales de pago de nómina).
- Partidos: partidos de la Selección Colombia de mayores (martj42/international_results) y
  del Atlético Junior (liga, Copa Colombia, Libertadores, Sudamericana; calendario de ESPN,
  D35). Cada partido del Junior de local se ubica en la localidad de su estadio (OSM).
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import holidays
import pandas as pd
import shapely
from dateutil.easter import easter

from src.config import ROOT

CAL_RAW = ROOT / "data" / "raw" / "calendar"
GEO_RAW = ROOT / "data" / "raw" / "geo"


def carnaval_dates_rule(year: int) -> tuple[date, date]:
    """Fechas por regla litúrgica: sábado a martes antes del Miércoles de Ceniza."""
    ash_wednesday = easter(year) - timedelta(days=46)
    return ash_wednesday - timedelta(days=4), ash_wednesday - timedelta(days=1)


def carnaval_table(years: range) -> pd.DataFrame:
    """Una fila por año: fechas de Carnaval, estado y origen del dato."""
    exc = pd.read_csv(CAL_RAW / "carnaval_exceptions.csv", dtype={"year": int})
    exc = exc.set_index("year")
    rows = []
    for y in years:
        start, end = carnaval_dates_rule(y)
        status, origin = "presencial", "regla_liturgica"
        if y in exc.index:
            row = exc.loc[y]
            status, origin = row["status"], "manual_con_fuente"
            if isinstance(row["start"], str):
                start, end = date.fromisoformat(row["start"]), date.fromisoformat(row["end"])
        rows.append({"year": y, "start": start, "end": end, "status": status, "origin": origin})
    return pd.DataFrame(rows)


def colombia_matches(start: date, end: date) -> pd.DataFrame:
    res = pd.read_csv(CAL_RAW / "international_results.csv", parse_dates=["date"])
    mask = (res["home_team"] == "Colombia") | (res["away_team"] == "Colombia")
    res = res[mask & res["date"].between(pd.Timestamp(start), pd.Timestamp(end))]
    return res[["date", "home_team", "away_team", "tournament", "city", "country"]]


def stadium_zones() -> dict[str, str]:
    """Estadio (nombre ESPN) -> localidad, con el centro del estadio en OSM."""
    from src.features.download import STADIUMS
    from src.features.geography import load_localidades

    raw = json.loads((GEO_RAW / "osm_estadios.json").read_text(encoding="utf-8"))
    centers = {e["id"]: e["center"] for e in raw["elements"]}
    polys = load_localidades()
    out = {}
    for name, (_, osm_id) in STADIUMS.items():
        c = centers[osm_id]
        point = shapely.Point(c["lon"], c["lat"])
        zones = [z for z, g in polys.items() if g.contains(point)]
        if len(zones) != 1:
            raise ValueError(f"el estadio {name} no cae en una sola localidad: {zones}")
        out[name] = zones[0]
    return out


def junior_matches(start: date, end: date) -> pd.DataFrame:
    """Partidos del Junior con su fecha local y, si fue de local en Barranquilla, la localidad."""
    m = pd.read_csv(CAL_RAW / "junior_matches.csv", parse_dates=["date_local"])
    m = m[m["date_local"].between(pd.Timestamp(start), pd.Timestamp(end))].copy()
    zones = stadium_zones()
    m["home_zone"] = m["venue"].map(zones).where(m["home"], None)
    unknown = m["home"] & m["venue_city"].eq("Barranquilla") & m["home_zone"].isna()
    if unknown.any():
        missing = m.loc[unknown, "venue"].unique()
        raise ValueError(f"estadio de Barranquilla sin localidad: {missing}")
    return m


def build_daily_calendar(start: date, end: date) -> pd.DataFrame:
    days = pd.date_range(start, end, freq="D")
    df = pd.DataFrame({"date": days})
    years = range(start.year, end.year + 1)

    co_holidays = holidays.Colombia(years=list(years), language="es")
    df["holiday"] = df["date"].dt.date.map(lambda d: d in co_holidays)
    df["holiday_name"] = df["date"].dt.date.map(lambda d: co_holidays.get(d, ""))

    # Puente: festivo en lunes (sábado-domingo-lunes) o en viernes (viernes-sábado-domingo).
    bridge = set()
    for d in co_holidays:
        if d.weekday() == 0:
            bridge |= {d - timedelta(days=2), d - timedelta(days=1), d}
        elif d.weekday() == 4:
            bridge |= {d, d + timedelta(days=1), d + timedelta(days=2)}
    df["bridge_day"] = df["date"].dt.date.isin(bridge)

    carn = carnaval_table(years)
    df["carnaval_day"] = False
    for _, r in carn[carn["status"] != "virtual"].iterrows():
        df.loc[
            df["date"].between(pd.Timestamp(r["start"]), pd.Timestamp(r["end"])), "carnaval_day"
        ] = True

    month_end = df["date"].dt.is_month_end
    df["quincena_day"] = (df["date"].dt.day == 15) | month_end

    matches = colombia_matches(start, end)
    df["colombia_match"] = df["date"].isin(matches["date"])
    # Partidos oficiales (eliminatorias, Copa América, Mundial): los amistosos movilizan menos.
    official = matches[~matches["tournament"].isin(FRIENDLY_TOURNAMENTS)]
    df["colombia_official_match"] = df["date"].isin(official["date"])

    jm = junior_matches(start, end)
    df["junior_match"] = df["date"].isin(jm["date_local"])
    df["junior_final"] = df["date"].isin(jm.loc[jm["stage_class"] == "final", "date_local"])
    df["junior_playoff"] = df["date"].isin(
        jm.loc[jm["stage_class"].isin(["playoff", "final"]), "date_local"]
    )
    home = jm.dropna(subset=["home_zone"]).drop_duplicates("date_local")
    df["junior_home_zone"] = df["date"].map(home.set_index("date_local")["home_zone"]).fillna("")
    return df


FRIENDLY_TOURNAMENTS = {"Friendly", "Kirin Challenge Cup", "Kirin Cup"}
