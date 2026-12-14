"""Tiendas sintéticas ubicadas en la geografía real (decisión D24).

- Cuántas por localidad: proporcional a la población GHSL 2020 (método del mayor residuo).
- Dónde: una celda poblada de ~90 m elegida con probabilidad proporcional a su población,
  más un desplazamiento uniforme dentro de la celda. La coordenada es sintética; la celda es real.
- Tipo: barrio, minimercado o estadero según las proporciones de config/generator.yaml.
- Base de demanda: tamaño típico del tipo por un efecto aleatorio log-normal de la tienda.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import ROOT

PROCESSED = ROOT / "data" / "processed"
CELL_DEG = 3 / 3600  # 3 segundos de arco


def allocate_by_share(n_total: int, shares: pd.Series) -> pd.Series:
    """Reparte n_total enteros según shares, con el método del mayor residuo."""
    raw = shares / shares.sum() * n_total
    base = np.floor(raw).astype(int)
    remainder = n_total - base.sum()
    order = (raw - base).sort_values(ascending=False).index[:remainder]
    base.loc[order] += 1
    return base


def generate_stores(cfg: dict, rng: np.random.Generator) -> pd.DataFrame:
    grid = pd.read_parquet(PROCESSED / "population_grid.parquet")
    zone_pop = grid.groupby("zone_id")["pop"].sum()
    zone_pop = zone_pop.loc[cfg["zones"]]  # orden de la configuración
    counts = allocate_by_share(cfg["stores"]["n_total"], zone_pop)

    types = list(cfg["store_types"])
    type_p = np.array([cfg["store_types"][t]["share"] for t in types])
    sd = cfg["noise"]["store_random_effect_sd"]

    rows = []
    for zone, n in counts.items():
        cells = grid[grid["zone_id"] == zone]
        p = cells["pop"].to_numpy() / cells["pop"].sum()
        idx = rng.choice(len(cells), size=n, replace=True, p=p)
        jitter = rng.uniform(-CELL_DEG / 2, CELL_DEG / 2, size=(n, 2))
        stype = rng.choice(types, size=n, p=type_p)
        effect = rng.normal(0.0, sd, size=n)
        for k in range(n):
            rows.append(
                {
                    "zone_id": zone,
                    "store_type": stype[k],
                    "lat": float(cells["lat"].iloc[idx[k]] + jitter[k, 0]),
                    "lon": float(cells["lon"].iloc[idx[k]] + jitter[k, 1]),
                    "store_effect_log": float(effect[k]),
                }
            )
    stores = pd.DataFrame(rows)
    stores.insert(0, "store_id", [f"T{i:04d}" for i in range(1, len(stores) + 1)])

    base = stores["store_type"].map(
        {t: v["base_boxes_per_week"] for t, v in cfg["store_types"].items()}
    )
    stores["base_log"] = np.log(base) + stores["store_effect_log"]
    logistics = pd.DataFrame(cfg["store_logistics"]).T
    stores = stores.join(logistics, on="store_type")
    stores["service_minutes"] = stores["service_minutes"].astype(int)
    stores["source"] = "synthetic"
    return stores
