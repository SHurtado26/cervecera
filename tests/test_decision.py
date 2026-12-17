"""Pruebas de la Fase 8: resultados de un despacho, vendedor de periódicos, igualar fill rate."""

import numpy as np
import pandas as pd
import pytest

from src.decision.dispatch import cost, match_fill, outcomes


def test_outcomes_count_shortage_and_leftover():
    o = outcomes(np.array([10.0, 5.0, 8.0]), np.array([7.0, 9.0, 8.0]))
    assert o["corto"] == 4 and o["sobrante"] == 3
    assert o["fill_rate"] == pytest.approx(1 - 4 / 24)
    assert o["semanas_agotadas"] == pytest.approx(1 / 3)
    assert cost(o, 4) == 4 * 4 + 3


def test_newsvendor_critical_fractile_minimizes_expected_cost():
    rng = np.random.default_rng(0)
    d = rng.gamma(4, 5, 200_000)
    r = 4
    taus = np.linspace(0.5, 0.95, 46)
    costs = [cost(outcomes(np.full_like(d, np.quantile(d, t)), d), r) for t in taus]
    assert taus[int(np.argmin(costs))] == pytest.approx(r / (1 + r), abs=0.02)


def test_match_fill_picks_closest_at_or_above_target():
    front = pd.DataFrame({"policy": "p", "param": [0.5, 0.6, 0.7, 0.8],
                          "fill_rate": [0.90, 0.93, 0.95, 0.97]})  # fmt: skip
    assert match_fill(front, "p", 0.94)["param"] == 0.7
    assert match_fill(front, "p", 0.99)["param"] == 0.8  # si nadie llega, el más alto
