"""Pruebas de la Fase 5: variables sin fuga, NB censurada y calibración conformal."""

import numpy as np
import pandas as pd
import pytest
from scipy.stats import nbinom

from src.models.censored_nb import conditional_mean, fit_censored_nb
from src.models.quantile import cqr

SYNTH = pytest.importorskip("pathlib").Path(__file__).resolve().parents[1] / "data" / "synthetic"
needs_data = pytest.mark.skipif(
    not (SYNTH / "sales_observed.parquet").exists(), reason="sin datos sintéticos (make generate)"
)


# ---------- NB censurada ----------
@pytest.mark.parametrize("mu,alpha,c", [(20.0, 0.15, 25), (5.0, 0.5, 3), (40.0, 0.05, 60)])
def test_conditional_mean_matches_direct_sum(mu, alpha, c):
    r = 1 / alpha
    p = r / (r + mu)
    k = np.arange(c, 5000)
    direct = (k * nbinom.pmf(k, r, p)).sum() / nbinom.sf(c - 1, r, p)
    got = conditional_mean(np.array([mu]), np.array([alpha]), np.array([float(c)]))[0]
    assert got == pytest.approx(direct, rel=1e-6)
    assert got >= c


def test_censored_nb_recovers_effect_and_hidden_demand():
    rng = np.random.default_rng(7)
    T, S = 260, 40
    x = (rng.random(T) < 0.2).astype(float)  # semanas de evento, +40 %
    a = rng.normal(np.log(20), 0.3, S)
    mu = np.exp(a[None, :] + np.log(1.4) * x[:, None])
    alpha = 0.1
    r = 1 / alpha
    demand = rng.negative_binomial(r, r / (r + mu))
    inventory = np.ceil(np.exp(a)[None, :] * 1.25).repeat(T, 0)  # se agota en los eventos
    sales = np.minimum(demand, inventory)
    cens = sales >= inventory
    assert 0.1 < cens.mean() < 0.5
    X = x[:, None, None] * np.ones((T, S, 1))
    types = np.array(["barrio"] * S)
    naive, _ = fit_censored_nb(sales, inventory, np.zeros_like(cens), X, ["evento"], types)
    fit, imputed = fit_censored_nb(sales, inventory, cens, X, ["evento"], types)
    true = np.log(1.4)
    assert abs(fit.coef[0] - true) < 0.05
    assert naive.coef[0] < true - 0.1  # sin corrección el efecto sale muy bajo
    hidden, recovered = demand[cens].sum(), imputed[cens].sum()
    assert abs(recovered / hidden - 1) < 0.05
    assert sales[cens].sum() / hidden < 0.9


# ---------- conformal ----------
def test_cqr_reaches_nominal_coverage_on_exchangeable_data():
    rng = np.random.default_rng(0)
    n = 4000
    y = rng.gamma(2.0, 10.0, n)
    q = np.column_stack([np.full(n, 15.0), np.full(n, 18.0), np.full(n, 22.0)])  # rango estrecho
    cal, test = slice(0, 2000), slice(2000, n)
    adj = cqr(q[cal], y[cal], q[test], 0.8)
    cov = np.mean((y[test] >= adj[:, 0]) & (y[test] <= adj[:, 2]))
    assert 0.77 <= cov <= 0.83
    np.testing.assert_array_equal(adj[:, 1], q[test][:, 1])  # el P50 no cambia
    assert (adj[:, 0] >= 0).all()


# ---------- sin fuga ----------
@needs_data
def test_panel_features_do_not_see_the_future(monkeypatch):
    import src.models.features as F

    base_stores, base = F.load_sales()
    p1 = F.build_panel([1, 8])
    cut = 300  # cambiar todas las ventas desde la semana 300 en adelante
    poisoned = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in base.items()}
    for k in ("sales", "stockout_flag"):
        poisoned[k][cut:] = 999.0
    monkeypatch.setattr(F, "load_sales", lambda: (base_stores, poisoned))
    p2 = F.build_panel([1, 8])
    feats = [c for c in F.feature_columns(p1) if c not in ("store_type", "zone_id")]
    origin_idx = p1["t_idx"] - p1["horizon"] + 1
    before = (origin_idx <= cut).to_numpy()  # orígenes que solo ven semanas < cut
    pd.testing.assert_frame_equal(
        p1.loc[before, feats].reset_index(drop=True), p2.loc[before, feats].reset_index(drop=True)
    )


@needs_data
def test_far_horizons_do_not_know_junior_finals_or_weather_forecast():
    import src.models.features as F

    p = F.build_panel([1, 2, 3, 8])
    far = p[p["horizon"] > 2]
    assert far["junior_final"].eq(0).all() and far["junior_playoff"].eq(0).all()
    assert p.loc[p["horizon"] == 1, "junior_final"].sum() > 0
    assert p.loc[p["horizon"] > 1, ["heat_fc", "rain_fc", "tmax_fc_anom"]].isna().all().all()
    h1 = p[(p["horizon"] == 1) & (p["week_start"] >= "2024-02-01")]
    assert h1["heat_fc"].notna().mean() > 0.9
    obs_cols = {"tmax_obs", "heat_obs", "rain_obs", "tmax_mean_c", "heat_excess_obs"}
    assert not obs_cols & set(F.feature_columns(p))  # el clima observado no es variable
