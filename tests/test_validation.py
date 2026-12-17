"""Pruebas de la Fase 7: Diebold-Mariano, Holm, intervalos agrupados y escenarios."""

import numpy as np
import pandas as pd
import pytest

from src.evaluation.dm import dm_test, holm, loss_differentials, pinball_loss


def test_dm_detects_a_clear_improvement_and_not_a_null_one():
    rng = np.random.default_rng(0)
    _, p_better = dm_test(rng.normal(-1.0, 1.0, 40))
    _, p_worse = dm_test(rng.normal(1.0, 1.0, 40))
    assert p_better < 0.001
    assert p_worse > 0.99


def test_dm_null_rejects_about_alpha():
    rng = np.random.default_rng(1)
    p = np.array([dm_test(rng.normal(0, 1, 12))[1] for _ in range(4000)])
    assert np.mean(p < 0.05) == pytest.approx(0.05, abs=0.012)  # HLN + t corrige n pequeño


def test_holm_steps_down_and_stops():
    p = np.array([0.001, 0.04, 0.012, 0.03, 0.2])
    # umbrales 0.01, 0.0125, 0.0167, 0.025, 0.05 sobre los p ordenados
    np.testing.assert_array_equal(holm(p, 0.05), [True, False, True, False, False])


def test_pinball_loss_matches_definition():
    df = pd.DataFrame({"q10": [8.0], "q50": [10.0], "q90": [12.0], "y_obs": [13.0]})
    expected = (0.1 * 5 + 0.5 * 3 + 0.9 * 1) / 3
    assert pinball_loss(df)[0] == pytest.approx(expected)


def test_loss_differentials_refuses_mismatched_rows():
    base = pd.DataFrame({"series_id": ["a", "b"], "origin": 0, "horizon": 1,
                         "q10": 1.0, "q50": 2.0, "q90": 3.0, "y_obs": 2.0})  # fmt: skip
    with pytest.raises(ValueError):
        loss_differentials(
            base.iloc[:1], base.iloc[:1].assign(series_id="c"), pd.Series({"a": "z"})
        )


def test_cluster_se_widens_when_weeks_share_a_shock():
    from src.evaluation.effects import cluster_se
    from src.models.censored_nb import fit_censored_nb

    rng = np.random.default_rng(2)
    T, S = 200, 40
    x = rng.binomial(1, 0.3, T).astype(float)
    shock = rng.normal(0, 0.15, T)  # choque común de la semana, no modelado
    mu = np.exp(np.log(20) + 0.2 * x[:, None] + shock[:, None]) * np.ones((1, S))
    r = 10.0
    y = rng.negative_binomial(r, r / (r + mu)).astype(float)
    X = np.broadcast_to(x[:, None, None], (T, S, 1)).copy()
    fit, yy = fit_censored_nb(y, np.full_like(y, 1e9), np.zeros_like(y, bool), X, ["x"],
                              np.array(["barrio"] * S))  # fmt: skip
    se, se_naive = cluster_se(fit, yy, X)
    assert se[0] > 2 * se_naive[0]  # 40 tiendas por semana no son 40 datos independientes
    assert abs(fit.coef[0] - 0.2) < 3 * se[0]


def test_sensitivity_scenarios_change_one_thing_and_leave_config_intact():
    from src.config import load_config
    from src.evaluation.sensitivity import scenario_config

    base = load_config("generator")
    half = scenario_config("efectos_x0.5")
    assert half["effects"]["december"]["effect_pct"] == pytest.approx(
        base["effects"]["december"]["effect_pct"] / 2
    )
    assert half["noise"] == base["noise"]
    assert scenario_config("agotados_25")["censoring"]["target_stockout_share"] == pytest.approx(
        [0.24, 0.26]
    )
    noisy = scenario_config("ruido_x1.5")["noise"]["dispersion_by_type"]
    assert noisy["barrio"] == pytest.approx(base["noise"]["dispersion_by_type"]["barrio"] / 2.25)
    assert load_config("generator") == base
