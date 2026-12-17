"""Pruebas de la Fase 6: distribución por tienda, PIT y suma de escenarios."""

import numpy as np
import pytest

from src.hierarchy.reconcile import aggregate, pit, quantile_fn


def test_quantile_fn_hits_the_three_quantiles_and_is_monotone():
    q = np.array([[10.0, 20.0, 35.0]])
    u = np.linspace(0.005, 0.995, 200)
    x = quantile_fn(np.repeat(q, len(u), 0), u)
    assert np.all(np.diff(x) >= 0)
    got = quantile_fn(np.repeat(q, 3, 0), np.array([0.1, 0.5, 0.9]))
    np.testing.assert_allclose(got, [10, 20, 35])
    assert quantile_fn(np.array([[0.0, 1.0, 5.0]]), np.array([0.01]))[0] == 0  # piso en cero


def test_pit_inverts_quantile_fn():
    rng = np.random.default_rng(3)
    q = np.sort(rng.gamma(3, 5, (500, 3)), axis=1)
    u = rng.uniform(0.02, 0.98, 500)
    x = quantile_fn(q, u)
    keep = x > 0
    np.testing.assert_allclose(pit(q, x)[keep], u[keep], atol=1e-9)


def test_pit_handles_degenerate_ranges():
    q = np.array([[5.0, 5.0, 5.0], [0.0, 0.0, 3.0]])
    u = pit(q, np.array([5.0, 0.0]))
    assert np.all((u >= 0.005) & (u <= 0.995))


def test_city_range_depends_on_how_stores_move_together():
    S, K = 100, 2000
    rng = np.random.default_rng(0)
    q = np.tile([8.0, 10.0, 12.0], (S, 1))
    common = rng.uniform(0.01, 0.99, K)
    together = np.repeat(common[:, None], S, axis=1)  # todas fallan igual
    apart = rng.uniform(0.01, 0.99, (K, S))  # independientes
    g = {"ciudad": np.arange(S)}
    w_together = np.ptp(aggregate(quantile_fn(q[None], together), g)["ciudad"][[0, 2]])
    w_apart = np.ptp(aggregate(quantile_fn(q[None], apart), g)["ciudad"][[0, 2]])
    assert w_together == pytest.approx(S * 4, rel=0.05)  # igual a sumar P10 y P90
    assert w_apart < w_together / 5  # la independencia encoge el rango ~ 1/sqrt(S)


def test_scenarios_are_coherent_across_levels():
    rng = np.random.default_rng(1)
    S = 12
    samples = rng.gamma(2, 5, (500, S))
    zones = {"a": np.arange(6), "b": np.arange(6, 12)}
    city_paths = samples.sum(axis=1)
    zone_paths = sum(samples[:, idx].sum(axis=1) for idx in zones.values())
    np.testing.assert_allclose(city_paths, zone_paths)  # cada escenario suma igual
    agg = aggregate(samples, {**zones, "ciudad": np.arange(S)})
    assert agg["ciudad"][1] == pytest.approx(np.median(city_paths))
