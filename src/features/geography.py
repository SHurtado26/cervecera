"""Geografía real de Barranquilla (mejora 3). Uso: python -m src.features.geography [--download]

- Localidades: los 5 polígonos oficiales tal como están en OpenStreetMap (ODbL).
- Población: GHS-POP R2023A, época 2020, grilla WGS84 de 3 segundos de arco (~90 m),
  número de personas por celda (JRC, CC BY 4.0).

Salidas en data/processed/:
- population_grid.parquet   una fila por celda poblada dentro de la ciudad: lat, lon, pop, zone_id
- population_by_zone.csv    población, proporción y área por localidad

Las tiendas del generador (Fase 2) se ubican dentro de estas celdas, con probabilidad
proporcional a su población. Sus coordenadas son sintéticas, pero caen donde vive gente.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import zipfile

import numpy as np
import pandas as pd
import rasterio
import requests
import shapely
from rasterio.windows import from_bounds
from shapely.geometry import LineString
from shapely.ops import polygonize, unary_union

from src.config import ROOT
from src.features.provenance import USER_AGENT, write_meta

GEO_RAW = ROOT / "data" / "raw" / "geo"
GHSL_DIR = ROOT / "data" / "external" / "ghsl"
PROCESSED = ROOT / "data" / "processed"

# Relaciones de OSM de las localidades (admin_level=8), consultadas el 2026-12-13.
LOCALIDADES = {
    13466677: "riomar",
    13466581: "norte_centro_historico",
    13466464: "suroccidente",
    13460108: "suroriente",
    13460109: "metropolitana",
}
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

GHSL_TILE = "GHS_POP_E2020_GLOBE_R2023A_4326_3ss_V1_0_R8_C11"
GHSL_URL = (
    "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_POP_GLOBE_R2023A/"
    f"GHS_POP_E2020_GLOBE_R2023A_4326_3ss/V1-0/tiles/{GHSL_TILE}.zip"
)
GHSL_NODATA = -200  # según el GHSL Data Package 2023, tabla 19
GHSL_LICENSE = (
    "CC BY 4.0, (c) European Union 1995-2026. Schiavina, Freire, MacManus (JRC/CIESIN), "
    "GHS-POP R2023A. Pesaresi et al. (2024), https://doi.org/10.1080/17538947.2024.2390454"
)


def download_localidades() -> None:
    ids = ",".join(str(i) for i in LOCALIDADES)
    query = f"[out:json][timeout:120];rel(id:{ids});out geom;"
    # Overpass es un servicio comunitario que a veces responde 429/502: hasta 4 intentos.
    for attempt in range(4):
        resp = requests.post(
            OVERPASS_URL, data={"data": query}, timeout=180, headers={"User-Agent": USER_AGENT}
        )
        if resp.status_code not in (429, 502, 503, 504):
            break
        time.sleep(15 * (attempt + 1))
    resp.raise_for_status()
    out = GEO_RAW / "osm_localidades.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(resp.content)
    write_meta(
        out,
        url=f"{OVERPASS_URL} (consulta: {query})",
        license="ODbL 1.0 - (c) OpenStreetMap contributors, https://www.openstreetmap.org/copyright",
        source="OpenStreetMap vía Overpass API: relaciones admin_level=8 de Barranquilla",
        notes="Polígonos de las 5 localidades.",
    )


def download_ghsl() -> None:
    GHSL_DIR.mkdir(parents=True, exist_ok=True)
    zpath = GHSL_DIR / f"{GHSL_TILE}.zip"
    resp = requests.get(GHSL_URL, timeout=600, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    zpath.write_bytes(resp.content)
    write_meta(
        zpath,
        url=GHSL_URL,
        license=GHSL_LICENSE,
        source="JRC Global Human Settlement Layer, GHS-POP R2023A, época 2020, 3 arcsec",
        notes="Celda R8_C11 (lat 9.1-19.1, lon -80 a -70). No se sube a git (21 MB).",
    )
    with zipfile.ZipFile(zpath) as zf:
        zf.extract(f"{GHSL_TILE}.tif", GHSL_DIR)


def load_localidades() -> dict[str, shapely.Geometry]:
    raw = json.loads((GEO_RAW / "osm_localidades.json").read_text(encoding="utf-8"))
    polys = {}
    for rel in raw["elements"]:
        outer = [
            LineString([(p["lon"], p["lat"]) for p in m["geometry"]])
            for m in rel["members"]
            if m["type"] == "way" and m.get("role") == "outer"
        ]
        poly = unary_union(list(polygonize(unary_union(outer))))
        if poly.is_empty:
            raise ValueError(f"no se pudo armar el polígono de la relación {rel['id']}")
        polys[LOCALIDADES[rel["id"]]] = poly
    missing = set(LOCALIDADES.values()) - set(polys)
    if missing:
        raise ValueError(f"faltan localidades: {missing}")
    return polys


def population_grid(polys: dict[str, shapely.Geometry]) -> pd.DataFrame:
    city = unary_union(list(polys.values()))
    minx, miny, maxx, maxy = city.bounds
    with rasterio.open(GHSL_DIR / f"{GHSL_TILE}.tif") as src:
        win = from_bounds(minx, miny, maxx, maxy, src.transform).round_offsets().round_lengths()
        pop = src.read(1, window=win)
        transform = src.window_transform(win)
    rows, cols = np.nonzero(pop > 0)
    xs, ys = rasterio.transform.xy(transform, rows, cols)  # centros de celda
    df = pd.DataFrame({"lon": np.asarray(xs), "lat": np.asarray(ys), "pop": pop[rows, cols]})
    df = df[df["pop"] != GHSL_NODATA]
    df["zone_id"] = None
    for zone, poly in polys.items():
        inside = shapely.contains_xy(poly, df["lon"].to_numpy(), df["lat"].to_numpy())
        df.loc[inside, "zone_id"] = zone
    return df.dropna(subset=["zone_id"]).reset_index(drop=True)


def zone_summary(grid: pd.DataFrame, polys: dict[str, shapely.Geometry]) -> pd.DataFrame:
    s = grid.groupby("zone_id")["pop"].sum().rename("population_ghsl_2020").to_frame()
    s["share"] = s["population_ghsl_2020"] / s["population_ghsl_2020"].sum()
    # Área aproximada en km2: grados a km con el coseno de la latitud del centroide.
    areas = {}
    for zone, poly in polys.items():
        lat = poly.centroid.y
        areas[zone] = poly.area * (111.32**2) * np.cos(np.radians(lat))
    s["area_km2"] = pd.Series(areas)
    s["density_per_km2"] = s["population_ghsl_2020"] / s["area_km2"]
    return s.reset_index()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true", help="descarga OSM y GHSL antes")
    args = parser.parse_args(argv)
    if args.download:
        download_localidades()
        download_ghsl()

    polys = load_localidades()
    grid = population_grid(polys)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    grid.to_parquet(PROCESSED / "population_grid.parquet", index=False)
    summary = zone_summary(grid, polys)
    summary.to_csv(PROCESSED / "population_by_zone.csv", index=False)
    print(summary.round(3).to_string(index=False))
    print(f"total GHSL 2020: {summary['population_ghsl_2020'].sum():,.0f} personas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
