"""Prueba de Diebold-Mariano con corrección de Holm (Fase 7, hipótesis H1).

La pérdida de cada pronóstico es la pinball promedio de P10, P50 y P90 de una tienda en una
semana. Para comparar dos modelos en una localidad se promedia la diferencia de pérdidas sobre
sus tiendas en cada fecha: queda una serie d_t (una por origen, o por origen y horizonte).

Estadístico DM con la corrección de muestra pequeña de Harvey, Leybourne y Newbold (1997) y
distribución t con n - 1 grados de libertad. Para un horizonte fijo, las fechas evaluadas están
separadas 4 semanas y no se solapan, así que la varianza se estima sin rezagos (lag = 0). Al
promediar los 8 horizontes de un origen, los promedios de orígenes vecinos comparten semanas
objetivo (h 5-8 de un origen son h 1-4 del siguiente), y se usa Newey-West con 1 rezago.

Prueba de una cola: H0 el modelo no es mejor; H1 su pérdida es menor (d = L_modelo - L_base < 0).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

TAUS = {"q10": 0.1, "q50": 0.5, "q90": 0.9}


def pinball_loss(df: pd.DataFrame, obs: str = "y_obs") -> np.ndarray:
    """Pinball promedio de los tres cuantiles, fila por fila."""
    y = df[obs].to_numpy(float)
    out = np.zeros(len(df))
    for col, tau in TAUS.items():
        d = y - df[col].to_numpy(float)
        out += np.maximum(tau * d, (tau - 1) * d)
    return out / len(TAUS)


def dm_test(d: np.ndarray, lag: int = 0) -> tuple[float, float]:
    """(estadístico, p de una cola) para H1: media de d < 0. HLN + t de Student."""
    d = np.asarray(d, float)
    n = len(d)
    dbar = d.mean()
    e = d - dbar
    gamma = [np.dot(e[k:], e[:-k] if k else e) / n for k in range(lag + 1)]
    var = gamma[0] + 2 * sum((1 - k / (lag + 1)) * gamma[k] for k in range(1, lag + 1))
    if var <= 0:
        return float("nan"), float("nan")
    dm = dbar / np.sqrt(var / n)
    h = lag + 1
    hln = np.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    stat = dm * hln
    return float(stat), float(stats.t.cdf(stat, df=n - 1))


def holm(pvalues: np.ndarray, alpha: float) -> np.ndarray:
    """Rechazos de Holm-Bonferroni, en el orden original."""
    p = np.asarray(pvalues, float)
    order = np.argsort(p)
    m = len(p)
    reject = np.zeros(m, dtype=bool)
    for rank, i in enumerate(order):
        if p[i] <= alpha / (m - rank):
            reject[i] = True
        else:
            break
    return reject


def loss_differentials(model: pd.DataFrame, base: pd.DataFrame, zones: pd.Series) -> pd.DataFrame:
    """Diferencia de pérdida (modelo - base) por localidad, origen y horizonte."""
    key = ["series_id", "origin", "horizon"]
    a = model.assign(loss=pinball_loss(model))[[*key, "loss"]]
    b = base.assign(loss=pinball_loss(base))[[*key, "loss"]]
    j = a.merge(b, on=key, suffixes=("_m", "_b"))
    if len(j) != len(a):
        raise ValueError("los pronósticos del modelo y de la base no cubren las mismas filas")
    j["zone_id"] = j["series_id"].map(zones)
    j["d"] = j["loss_m"] - j["loss_b"]
    return j.groupby(["zone_id", "origin", "horizon"], as_index=False).agg(
        d=("d", "mean"), loss_m=("loss_m", "mean"), loss_b=("loss_b", "mean")
    )


def dm_table(diffs: pd.DataFrame, horizons: tuple[int, int], alpha: float) -> pd.DataFrame:
    """Prueba por localidad con los horizontes del rango promediados por origen; Holm sobre 5."""
    lo, hi = horizons
    sub = diffs[diffs["horizon"].between(lo, hi)]
    rows = []
    for zone, g in sub.groupby("zone_id"):
        s = g.groupby("origin")[["d", "loss_m", "loss_b"]].mean().sort_index()
        lag = 1 if hi - lo + 1 > 4 else 0
        stat, p = dm_test(s["d"].to_numpy(), lag=lag)
        gain = 1 - s["loss_m"].mean() / s["loss_b"].mean()
        rows.append({"zone_id": zone, "n": len(s), "mejora": gain, "dm": stat, "p": p})
    out = pd.DataFrame(rows)
    out["significativo_holm"] = holm(out["p"].to_numpy(), alpha)
    return out


def dm_by_horizon(diffs: pd.DataFrame, alpha: float) -> pd.DataFrame:
    """Detalle: una prueba por localidad y horizonte (40), Holm sobre todas."""
    rows = []
    for (zone, h), g in diffs.groupby(["zone_id", "horizon"]):
        g = g.sort_values("origin")
        stat, p = dm_test(g["d"].to_numpy(), lag=0)
        gain = 1 - g["loss_m"].mean() / g["loss_b"].mean()
        rows.append({"zone_id": zone, "horizon": h, "mejora": gain, "dm": stat, "p": p})
    out = pd.DataFrame(rows)
    out["significativo_holm"] = holm(out["p"].to_numpy(), alpha)
    return out
