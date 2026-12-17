"""Validación formal de las hipótesis pre-registradas (Fase 7): H1 con Diebold-Mariano y Holm.

Las demás piezas de la fase tienen su propio módulo y se resumen aquí si ya corrieron:
H4-H6 en src/evaluation/effects.py, H7 en src/evaluation/weather_value.py y la sensibilidad en
src/evaluation/sensitivity.py.

Uso: python -m src.evaluation.validate   -> outputs/validation/dm.csv, dm_by_horizon.csv
"""

from __future__ import annotations

import sys

import pandas as pd

from src.config import ROOT, config_hash, load_config
from src.evaluation.dm import dm_by_horizon, dm_table, loss_differentials
from src.evaluation.effects import MAIN_EFFECTS
from src.models.baselines import load_generator_hash

OUT = ROOT / "outputs" / "validation"

# (modelo, base, horizontes, etiqueta): la vara de la enmienda 1 y la original.
COMPARISONS = [
    ("lgbm_venta_cqr", "auto_theta", (1, 8), "enmienda 1"),
    ("lgbm_venta_cqr", "auto_ets", (1, 4), "original"),
    ("nb_estructural", "auto_theta", (1, 8), "enmienda 1"),
    ("nb_estructural", "auto_ets", (1, 4), "original"),
    ("lgbm_venta_cqr", "ma4", (1, 8), "práctica actual"),
]


def run() -> tuple[pd.DataFrame, pd.DataFrame]:
    alpha = load_config("experiment")["significance"]["alpha"]
    fq = pd.read_parquet(ROOT / "outputs" / "quantile" / "forecasts.parquet")
    fb = pd.read_parquet(ROOT / "outputs" / "baselines" / "forecasts.parquet")
    fb = fb[fb["level"] == "tienda"]
    stores = pd.read_parquet(ROOT / "data" / "synthetic" / "stores.parquet")
    zones = stores.set_index("store_id")["zone_id"]
    pooled, detail = [], []
    for model, base, hr, tag in COMPARISONS:
        d = loss_differentials(fq[fq["model"] == model], fb[fb["model"] == base], zones)
        meta = {"model": model, "base": base, "horizons": f"{hr[0]}-{hr[1]}", "vara": tag}
        pooled.append(dm_table(d, hr, alpha).assign(**meta))
        d = d[d["horizon"].between(*hr)]
        detail.append(dm_by_horizon(d, alpha).assign(**meta))
    return pd.concat(pooled, ignore_index=True), pd.concat(detail, ignore_index=True)


def log(dm: pd.DataFrame) -> None:
    """Registra en outputs/experiments.csv H1 (localidades que pasan DM) y, si ya corrieron,
    H4-H7 (efectos y clima)."""
    exp = ROOT / "outputs" / "experiments.csv"
    prev = pd.read_csv(exp)
    prev = prev[~prev["run_id"].astype(str).str.startswith("fase7-")]
    g = dm.groupby(["model", "base", "horizons", "vara"], as_index=False).agg(
        n=("significativo_holm", "sum")
    )
    rows = pd.DataFrame({
        "run_id": [f"fase7-dm-{r.model}-vs-{r.base}-h{r.horizons}" for r in g.itertuples()],
        "date": pd.Timestamp.now().strftime("%Y-%m-%d"),
        "phase": 7,
        "model": g["model"],
        "params": "src/evaluation/dm.py",
        "data_version": load_generator_hash(),
        "config_hash": config_hash("experiment"),
        "metric": "localidades_dm_holm_de_5",
        "value": g["n"],
        "notes": [f"vs {r.base}; vara {r.vara}" for r in g.itertuples()],
    })  # fmt: skip
    extra = []
    if (OUT / "effects.csv").exists():
        e = pd.read_csv(OUT / "effects.csv").set_index("variable")
        main = e.loc[list(MAIN_EFFECTS)]
        extra += [("fase7-h4-efectos", "nb_censurada", "efectos_recuperados_de_10",
                   int(main["contiene_verdad"].sum()), "intervalo 90 % agrupado por semana"),
                  ("fase7-h5-placebo", "nb_censurada", "placebo_coef_log",
                   round(float(e.loc["placebo", "coef"]), 5),
                   f"contiene cero: {bool(e.loc['placebo', 'contiene_cero'])}")]  # fmt: skip
    if (OUT / "weather_value.csv").exists():
        w = pd.read_csv(OUT / "weather_value.csv").set_index("variant")["wape_p50"]
        extra.append(
            (
                "fase7-h7-clima",
                "lgbm_venta",
                "wape_p50_pronostico_menos_observado",
                round(float(w["pronostico"] - w["observado"]), 5),
                "h = 1, 2024-2025",
            )
        )
    if extra:
        rows = pd.concat([rows, pd.DataFrame({
            "run_id": [x[0] for x in extra], "date": rows["date"].iloc[0], "phase": 7,
            "model": [x[1] for x in extra], "params": "src/evaluation",
            "data_version": rows["data_version"].iloc[0],
            "config_hash": rows["config_hash"].iloc[0],
            "metric": [x[2] for x in extra], "value": [x[3] for x in extra],
            "notes": [x[4] for x in extra],
        })], ignore_index=True)  # fmt: skip
    pd.concat([prev, rows], ignore_index=True).to_csv(exp, index=False, lineterminator="\n")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    dm, detail = run()
    dm.to_csv(OUT / "dm.csv", index=False, float_format="%.6f", lineterminator="\n")
    detail.to_csv(OUT / "dm_by_horizon.csv", index=False, float_format="%.6f", lineterminator="\n")
    log(dm)
    print(dm.round(4).to_string())
    print(detail.groupby(["model", "base", "horizons"])["significativo_holm"].agg(["sum", "size"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
