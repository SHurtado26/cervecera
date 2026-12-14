"""Carga y validación de los archivos de configuración en config/."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"


def load_config(name: str) -> dict[str, Any]:
    """Lee config/<name>.yaml y devuelve un diccionario."""
    path = CONFIG_DIR / f"{name}.yaml"
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def config_hash(name: str) -> str:
    """Hash corto del archivo de configuración, para registrar qué versión produjo un resultado."""
    data = (CONFIG_DIR / f"{name}.yaml").read_bytes()
    return hashlib.sha256(data).hexdigest()[:12]


def validate_experiment(cfg: dict[str, Any]) -> None:
    """Falla con un mensaje claro si experiment.yaml no es coherente."""
    if not isinstance(cfg.get("seed"), int):
        raise ValueError("seed debe ser un entero")

    horizons = cfg["horizons"]
    if horizons != sorted(set(horizons)) or min(horizons) < 1:
        raise ValueError("horizons debe ser una lista creciente de enteros >= 1")

    quantiles = cfg["quantiles"]
    if quantiles != sorted(quantiles) or not all(0 < q < 1 for q in quantiles):
        raise ValueError("quantiles debe estar ordenado y dentro de (0, 1)")

    cal = cfg["calibration"]
    implied = round(quantiles[-1] - quantiles[0], 10)
    if abs(implied - cal["nominal_coverage"]) > 1e-9:
        raise ValueError(
            f"nominal_coverage={cal['nominal_coverage']} no coincide con el intervalo "
            f"de cuantiles extremos ({implied})"
        )

    ro = cfg["rolling_origin"]
    if ro["scheme"] != "expanding":
        raise ValueError("el protocolo exige origen móvil con ventana creciente")
    if ro["n_folds"] < 1 or ro["step_weeks"] < 1 or ro["min_train_weeks"] < 52:
        raise ValueError("rolling_origin necesita n_folds>=1, step_weeks>=1 y >=52 semanas")


def validate_generator(cfg: dict[str, Any]) -> None:
    """Falla si generator.yaml tiene efectos sin marcar o proporciones incoherentes."""
    shares = sum(t["share"] for t in cfg["store_types"].values())
    if abs(shares - 1.0) > 1e-9:
        raise ValueError(f"las proporciones de store_types suman {shares}, no 1")

    for name, eff in cfg["effects"].items():
        for key in ("effect_pct", "status", "source"):
            if key not in eff:
                raise ValueError(f"el efecto '{name}' no tiene '{key}'")
        if eff["effect_pct"] <= -1:
            raise ValueError(f"el efecto '{name}' implica demanda negativa")
        if eff.get("scope", "all") not in ("all", "venue_zone"):
            raise ValueError(f"el efecto '{name}' tiene un scope desconocido: {eff['scope']}")

    for stype, mult in cfg["heterogeneity"].items():
        if stype not in cfg["store_types"]:
            raise ValueError(f"heterogeneity menciona un tipo inexistente: {stype}")
        unknown = set(mult) - set(cfg["effects"])
        if unknown:
            raise ValueError(f"heterogeneity de '{stype}' menciona efectos inexistentes: {unknown}")
