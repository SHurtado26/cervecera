"""Descarga de datos públicos (Capa A). Uso: python -m src.features.download

Fuentes verificadas el 2026-12-13 (documentación vigente revisada ese día):
- Open-Meteo Historical Weather API (ERA5), CC BY 4.0.
- Open-Meteo Previous Model Runs API (pronósticos archivados por días de anticipación), CC BY 4.0.
- DANE, Encuesta Mensual de Comercio, índices empalmados 2013-2026.
- martj42/international_results (resultados de selecciones), CC0 1.0.

Si una descarga falla, el script se detiene con el error: no se inventan datos de reemplazo.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import requests

from src.config import ROOT
from src.features.provenance import USER_AGENT, write_meta

RAW = ROOT / "data" / "raw"

# Centro de Barranquilla (Paseo Bolívar). Open-Meteo devuelve la celda de grilla más cercana.
LAT, LON = 10.9685, -74.7813
TZ = "America/Bogota"

OPEN_METEO_LICENSE = (
    "CC BY 4.0 - Weather data by Open-Meteo.com (https://open-meteo.com/). "
    "Generated using Copernicus Climate Change Service information."
)

WEATHER_START = "1981-01-01"  # 45 años para climatología y probabilidades de escenarios
FORECAST_START = "2024-01-01"  # la Previous Runs API archiva la mayoría de modelos desde 2024


def _get(url: str, params: dict | None = None, timeout: int = 180) -> requests.Response:
    resp = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    return resp


def download_weather_observed(end_date: str) -> Path:
    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": LAT,
        "longitude": LON,
        "start_date": WEATHER_START,
        "end_date": end_date,
        "daily": "temperature_2m_max,temperature_2m_mean,precipitation_sum",
        "timezone": TZ,
        "models": "era5",
    }
    resp = _get(url, params)
    out = RAW / "weather" / "openmeteo_era5_daily.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(resp.content)
    write_meta(
        out,
        url=resp.url,
        license=OPEN_METEO_LICENSE,
        source="Open-Meteo Historical Weather API, modelo ERA5",
        notes="Clima diario observado (reanálisis) en la celda de grilla de Barranquilla.",
    )
    return out


def download_weather_forecast_archive(end_date: str) -> Path:
    """Pronósticos tal como se emitieron 1 a 7 días antes (variables *_previous_dayN)."""
    url = "https://previous-runs-api.open-meteo.com/v1/forecast"
    leads = range(1, 8)
    hourly = ",".join(
        [f"temperature_2m_previous_day{d}" for d in leads]
        + [f"precipitation_previous_day{d}" for d in leads]
        + ["temperature_2m", "precipitation"]
    )
    params = {
        "latitude": LAT,
        "longitude": LON,
        "start_date": FORECAST_START,
        "end_date": end_date,
        "hourly": hourly,
        "timezone": TZ,
    }
    resp = _get(url, params, timeout=300)
    out = RAW / "weather" / "openmeteo_previous_runs_hourly.json"
    out.write_bytes(resp.content)
    write_meta(
        out,
        url=resp.url,
        license=OPEN_METEO_LICENSE,
        source="Open-Meteo Previous Model Runs API (modelo best_match)",
        notes=(
            "Pronóstico horario emitido N días antes de la hora válida (N=1..7). "
            "Disponible desde enero de 2024 para la mayoría de modelos."
        ),
    )
    return out


def download_dane_emc() -> Path:
    name = "anex-EMC-SeriesIndiceEmpalmados-sep2026.xlsx"
    url = f"https://www.dane.gov.co/files/operaciones/EMC/{name}"
    resp = _get(url)
    out = RAW / "dane" / name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(resp.content)
    write_meta(
        out,
        url=url,
        license="Datos abiertos DANE; citar la fuente: DANE - Encuesta Mensual de Comercio (EMC).",
        source="DANE, EMC, índices empalmados de ventas por línea de mercancía (ene 2013-sep 2026)",
        notes=(
            "Hoja 1.2: valores reales, base 2019=100, total nacional. Se usa la columna "
            "'2. Bebidas alcohólicas, cigarros, cigarrillos y productos del tabaco'. "
            "Cifras provisionales (p) sujetas a revisión por el DANE."
        ),
    )
    return out


def download_football_results() -> Path:
    url = "https://raw.githubusercontent.com/martj42/international_results/master/results.csv"
    resp = _get(url)
    out = RAW / "calendar" / "international_results.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(resp.content)
    write_meta(
        out,
        url=url,
        license="CC0 1.0 Universal (https://github.com/martj42/international_results)",
        source="Mart Jürisoo, International football results from 1872",
        notes="Solo selecciones nacionales masculinas mayores. Se filtran partidos de Colombia.",
    )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end-date", default="2026-12-06", help="último día de clima (yyyy-mm-dd)")
    args = parser.parse_args(argv)

    steps = [
        ("clima observado ERA5", lambda: download_weather_observed(args.end_date)),
        ("pronóstico archivado", lambda: download_weather_forecast_archive(args.end_date)),
        ("DANE EMC", download_dane_emc),
        ("partidos de selecciones", download_football_results),
    ]
    for label, fn in steps:
        path = fn()
        print(f"ok  {label}: {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
