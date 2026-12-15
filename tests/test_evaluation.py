"""Pruebas de la validación con origen móvil, las métricas y los modelos base (Fase 4)."""

import numpy as np
import pandas as pd
import pytest

from src.config import load_config
from src.evaluation.metrics import bias, coverage, mean_pinball, pinball, smape, wape
from src.evaluation.rolling import rolling_origins, split
from src.models.baselines import SIMPLE, simple_forecast, simple_point

WEEKS = pd.date_range("2019-01-07", "2025-12-29", freq="W-MON")


@pytest.fixture(scope="module")
def cfg():
    return load_config("experiment")


# ---------- orígenes ----------
def test_origins_follow_config(cfg):
    o = rolling_origins(WEEKS, cfg)
    assert len(o) == cfg["rolling_origin"]["n_folds"]
    steps = {(b - a).days for a, b in zip(o[:-1], o[1:], strict=True)}
    assert steps == {7 * cfg["rolling_origin"]["step_weeks"]}
    # El último horizonte del último origen es la última semana con datos.
    assert o[-1] + pd.to_timedelta(7 * (max(cfg["horizons"]) - 1), unit="D") == WEEKS[-1]
    assert WEEKS.get_loc(o[0]) >= cfg["rolling_origin"]["min_train_weeks"]


def test_origins_fail_without_enough_history(cfg):
    with pytest.raises(ValueError):
        rolling_origins(WEEKS[:150], cfg)


def test_split_has_no_overlap(cfg):
    df = pd.DataFrame({"week_start": WEEKS, "y": range(len(WEEKS))})
    origin = rolling_origins(WEEKS, cfg)[0]
    train, test = split(df, origin, 8)
    assert train["week_start"].max() < origin <= test["week_start"].min()
    assert len(test) == 8


# ---------- sin fuga de información ----------
@pytest.mark.parametrize("method", SIMPLE)
def test_simple_models_never_see_the_future(method):
    rng = np.random.default_rng(0)
    y = rng.poisson(20, size=(len(WEEKS), 4)).astype(float)
    o = 200
    q = simple_forecast(y, method, o, [1, 4, 8])
    y2 = y.copy()
    y2[o:] = 1e9  # cambiar todo lo posterior al origen no puede cambiar el pronóstico
    q2 = simple_forecast(y2, method, o, [1, 4, 8])
    for a, b in zip(q, q2, strict=True):
        np.testing.assert_array_equal(a, b)


def test_simple_point_definitions():
    y = np.arange(400, dtype=float)[:, None]
    t, h = 300, 3  # origen 298
    assert simple_point(y, "naive", t, h)[0] == 297
    assert simple_point(y, "ma4", t, h)[0] == np.mean([294, 295, 296, 297])
    assert simple_point(y, "seasonal_naive", t, h)[0] == 248
    assert simple_point(y, "seasonal_mean", t, h)[0] == np.mean([248, 196, 144])


def test_intervals_are_ordered_and_non_negative():
    rng = np.random.default_rng(1)
    y = rng.poisson(15, size=(len(WEEKS), 6)).astype(float)
    for method in SIMPLE:
        q10, q50, q90 = simple_forecast(y, method, 250, [1, 2, 8])
        assert (q10 >= 0).all() and (q10 <= q90).all()


# ---------- métricas ----------
def test_pinball_known_values():
    y = np.array([10.0])
    assert pinball(y, np.array([8.0]), 0.9) == pytest.approx(0.9 * 2)
    assert pinball(y, np.array([12.0]), 0.9) == pytest.approx(0.1 * 2)
    assert pinball(y, np.array([12.0]), 0.5) == pytest.approx(1.0)
    assert mean_pinball(y, {0.5: np.array([10.0])}) == 0


def test_point_and_interval_metrics():
    y = np.array([10.0, 20.0, 0.0])
    p = np.array([12.0, 18.0, 0.0])
    assert wape(y, p) == pytest.approx(4 / 30)
    assert smape(y, p) == pytest.approx((4 / 22 + 4 / 38 + 0) / 3)
    assert bias(y, p) == pytest.approx(0.0)
    assert coverage(y, p - 1, p + 1) == pytest.approx(1 / 3)
