"""Pruebas de la Fase 0: la configuración existe, es coherente y la estructura está completa."""

import copy

import pytest

from src.config import ROOT, config_hash, load_config, validate_experiment, validate_generator

REQUIRED_PATHS = [
    "README.md",
    "MODEL_CARD.md",
    "INTERFACE.md",
    "config/generator.yaml",
    "config/features.yaml",
    "config/experiment.yaml",
    "data/raw",
    "data/synthetic",
    "data/processed",
    "src/generator",
    "src/features",
    "src/models",
    "src/hierarchy",
    "src/decision",
    "src/scenarios",
    "src/export",
    "src/mcp_server",
    "notebooks",
    "dashboard",
    "tests",
    "outputs/handoff",
    "Makefile",
    "pyproject.toml",
]


@pytest.mark.parametrize("rel", REQUIRED_PATHS)
def test_structure_exists(rel):
    assert (ROOT / rel).exists(), f"falta {rel}"


def test_experiment_config_is_valid():
    validate_experiment(load_config("experiment"))


def test_generator_config_is_valid():
    validate_generator(load_config("generator"))


def test_generator_effects_are_labeled_as_assumptions():
    # Ningún efecto puede presentarse como hecho del mercado sin fuente.
    effects = load_config("generator")["effects"]
    for name, eff in effects.items():
        if eff["status"] != "supuesto_simulacion":
            assert eff["source"] != "pendiente_calibracion", f"{name} sin fuente"


def test_features_config_loads():
    cfg = load_config("features")
    assert 52 in cfg["lags_weeks"]
    assert min(cfg["lags_weeks"]) >= 1  # nada de rezago 0: sería fuga de datos


def test_validation_rejects_bad_quantiles():
    cfg = copy.deepcopy(load_config("experiment"))
    cfg["quantiles"] = [0.9, 0.5, 0.1]
    with pytest.raises(ValueError):
        validate_experiment(cfg)


def test_validation_rejects_sliding_window():
    cfg = copy.deepcopy(load_config("experiment"))
    cfg["rolling_origin"]["scheme"] = "sliding"
    with pytest.raises(ValueError):
        validate_experiment(cfg)


def test_validation_rejects_bad_shares():
    cfg = copy.deepcopy(load_config("generator"))
    cfg["store_types"]["barrio"]["share"] = 0.9
    with pytest.raises(ValueError):
        validate_generator(cfg)


def test_config_hash_is_stable():
    assert config_hash("experiment") == config_hash("experiment")
    assert len(config_hash("experiment")) == 12
