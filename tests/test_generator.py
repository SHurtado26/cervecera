"""Pruebas de la Fase 2: el generador produce lo que dice la configuración."""

import copy

import numpy as np
import pandas as pd
import pytest
import shapely

from src.config import ROOT, load_config
from src.generator.simulate import (
    apply_censoring,
    draw_demand,
    log_mu,
    run,
    true_effects,
    weekly_drivers,
)

needs_geo = pytest.mark.skipif(
    not (ROOT / "data" / "processed" / "population_grid.parquet").exists(),
    reason="falta data/processed/population_grid.parquet (make exog)",
)


@pytest.fixture(scope="module")
def cfg():
    return load_config("generator")


@pytest.fixture(scope="module")
def out():
    return run()


# ---------- efectos sobre la media (determinístico) ----------
def _one_store_per_type(cfg):
    return pd.DataFrame(
        {"store_type": list(cfg["store_types"]), "base_log": [0.0] * len(cfg["store_types"])}
    )


@pytest.mark.parametrize(
    "effect", ["carnaval", "quincena", "december", "match", "rain", "junior_match", "junior_final"]
)
def test_mean_responds_exactly_to_each_effect(cfg, effect):
    """Quitar un efecto cambia log μ exactamente en β verdadero, solo en sus semanas."""
    stores = _one_store_per_type(cfg)
    drivers = weekly_drivers(cfg)
    placebo = np.zeros(len(drivers))
    coefs = [0.0, 0.0, 0.0, 0.0]

    eff = true_effects(cfg)
    cfg_off = copy.deepcopy(cfg)
    cfg_off["effects"][effect]["effect_pct"] = 0.0
    eff_off = true_effects(cfg_off)

    on = log_mu(stores, drivers, eff, cfg, coefs, placebo)
    off = log_mu(stores, drivers, eff_off, cfg_off, coefs, placebo)
    x = drivers[{"rain": "rain"}.get(effect, effect)].to_numpy()

    for i, stype in enumerate(stores["store_type"]):
        sel = (eff["effect"] == effect) & (eff["store_type"] == stype)
        beta = eff.loc[sel, "beta_log"].item()
        np.testing.assert_allclose(on[i] - off[i], beta * x, atol=1e-12)


def test_heterogeneity_is_applied(cfg):
    eff = true_effects(cfg)

    def pct(effect, stype):  # junior_home tiene una fila por localidad: el índice no es único
        sel = (eff["effect"] == effect) & (eff["store_type"] == stype)
        return eff.loc[sel, "effect_pct_true"].item()

    assert pct("carnaval", "estadero") == pytest.approx(0.30 * 1.5)
    assert pct("carnaval", "barrio") == pytest.approx(0.30)
    assert pct("match", "estadero") == pytest.approx(0.10 * 2.0)


def test_placebo_has_no_effect(cfg):
    stores = _one_store_per_type(cfg)
    drivers = weekly_drivers(cfg)
    eff = true_effects(cfg)
    coefs = [0.0] * 4
    a = log_mu(stores, drivers, eff, cfg, coefs, np.zeros(len(drivers)))
    b = log_mu(stores, drivers, eff, cfg, coefs, np.random.default_rng(1).normal(size=len(drivers)))
    np.testing.assert_array_equal(a, b)


# ---------- distribución ----------
def test_negative_binomial_mean_and_variance():
    rng = np.random.default_rng(7)
    mu = np.full((1, 200_000), 20.0)
    d = draw_demand(mu, np.array([8.0]), rng)
    assert d.mean() == pytest.approx(20.0, rel=0.01)
    assert d.var() == pytest.approx(20 + 20**2 / 8, rel=0.03)


# ---------- censura ----------
def test_censoring_rules():
    rng = np.random.default_rng(3)
    demand = rng.poisson(20, size=(50, 60))
    sales, inv = apply_censoring(demand, np.full(50, 20.0), 1.2, 4)
    assert (sales <= demand).all()
    assert (sales <= inv).all()
    not_cens = demand <= inv
    assert (sales[not_cens] == demand[not_cens]).all()
    assert (sales[~not_cens] == inv[~not_cens]).all()


# ---------- corrida completa ----------
@needs_geo
def test_full_run_outputs(out, cfg):
    m = out["manifest"]
    lo, hi = cfg["censoring"]["target_stockout_share"]
    assert lo <= m["censored_share_true"] <= hi
    d, s = out["demand_true"], out["sales_observed"]
    assert len(d) == len(s) == m["n_stores"] * m["n_weeks"]
    assert (s["sales"].to_numpy() <= d["demand"].to_numpy()).all()
    # Cada semana con demanda censurada se ve como agotado.
    censored = d["demand"].to_numpy() > s["inventory"].to_numpy()
    assert s["stockout_flag"].to_numpy()[censored].all()
    # La media simulada coincide con μ en el agregado.
    assert d["demand"].sum() / d["mu"].sum() == pytest.approx(1.0, abs=0.01)


@needs_geo
def test_stores_follow_population_and_polygons(out, cfg):
    from src.features.geography import load_localidades

    stores = out["stores"]
    assert len(stores) == cfg["stores"]["n_total"]
    assert stores["store_id"].is_unique
    pop = pd.read_csv(ROOT / "data" / "processed" / "population_by_zone.csv").set_index("zone_id")
    expected = pop["share"] * len(stores)
    counts = stores["zone_id"].value_counts()
    assert (abs(counts - expected.loc[counts.index]) < 1).all()
    polys = load_localidades()
    for zone, g in stores.groupby("zone_id"):
        inside = shapely.contains_xy(polys[zone], g["lon"].to_numpy(), g["lat"].to_numpy())
        assert (
            inside.mean() > 0.95
        ), zone  # el desplazamiento dentro de la celda puede salir al borde


@needs_geo
def test_same_seed_same_data(out):
    again = run()
    assert again["manifest"]["data_hash"] == out["manifest"]["data_hash"]


@needs_geo
def test_different_seed_different_data(out):
    other = run(seed=123)
    assert other["manifest"]["data_hash"] != out["manifest"]["data_hash"]


def test_junior_home_only_moves_the_stadium_zone(cfg):
    """El partido de local suma β solo a las tiendas de la localidad del estadio esa semana."""
    zones = cfg["zones"]
    stores = pd.DataFrame(
        {
            "store_type": ["barrio"] * len(zones),
            "zone_id": zones,
            "base_log": [0.0] * len(zones),
        }
    )
    drivers = weekly_drivers(cfg)
    coefs, placebo = [0.0] * 4, np.zeros(len(drivers))
    cfg_off = copy.deepcopy(cfg)
    cfg_off["effects"]["junior_home"]["effect_pct"] = 0.0
    diff = log_mu(stores, drivers, true_effects(cfg), cfg, coefs, placebo) - log_mu(
        stores, drivers, true_effects(cfg_off), cfg_off, coefs, placebo
    )
    beta = np.log1p(cfg["effects"]["junior_home"]["effect_pct"])
    for i, zone in enumerate(zones):
        expected = beta * drivers[f"junior_home_{zone}"].to_numpy()
        np.testing.assert_allclose(diff[i], expected, atol=1e-12)
    # El estadio Metropolitano está en la localidad Metropolitana: ahí se concentra el efecto.
    assert drivers["junior_home_metropolitana"].sum() > 100
    assert drivers["junior_home_riomar"].sum() == 0
