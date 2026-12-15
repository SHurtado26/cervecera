"""Métricas de pronóstico puntual y probabilístico.

Todas reciben arreglos alineados (misma forma) y devuelven un número. Los cuantiles se
evalúan con la pérdida pinball; el intervalo P10-P90 con su cobertura y su ancho.
"""

from __future__ import annotations

import numpy as np


def pinball(y: np.ndarray, q: np.ndarray, tau: float) -> float:
    """Pérdida pinball media del cuantil tau."""
    d = np.asarray(y, float) - np.asarray(q, float)
    return float(np.mean(np.maximum(tau * d, (tau - 1) * d)))


def mean_pinball(y: np.ndarray, quantiles: dict[float, np.ndarray]) -> float:
    """Promedio de la pinball sobre los cuantiles dados (aproxima el CRPS)."""
    return float(np.mean([pinball(y, q, tau) for tau, q in quantiles.items()]))


def wape(y: np.ndarray, p: np.ndarray) -> float:
    """Error absoluto ponderado: Σ|y - p| / Σ|y|."""
    y, p = np.asarray(y, float), np.asarray(p, float)
    return float(np.abs(y - p).sum() / np.abs(y).sum())


def smape(y: np.ndarray, p: np.ndarray) -> float:
    """sMAPE en [0, 2]; los pares con y = p = 0 cuentan como error cero."""
    y, p = np.asarray(y, float), np.asarray(p, float)
    den = np.abs(y) + np.abs(p)
    ratio = np.divide(2 * np.abs(y - p), den, out=np.zeros_like(den), where=den > 0)
    return float(ratio.mean())


def coverage(y: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> float:
    """Proporción de valores dentro de [lo, hi]."""
    y = np.asarray(y, float)
    return float(np.mean((y >= lo) & (y <= hi)))


def mean_width(lo: np.ndarray, hi: np.ndarray) -> float:
    return float(np.mean(np.asarray(hi, float) - np.asarray(lo, float)))


def bias(y: np.ndarray, p: np.ndarray) -> float:
    """Sesgo relativo: Σ(p - y) / Σy. Negativo = el pronóstico se queda corto."""
    y, p = np.asarray(y, float), np.asarray(p, float)
    return float((p - y).sum() / y.sum())


def summarize(df, obs_col: str = "y_obs") -> dict[str, float]:
    """Métricas de un DataFrame con columnas q10, q50, q90 y la columna observada."""
    y = df[obs_col].to_numpy(float)
    return {
        "pinball": mean_pinball(y, {0.1: df["q10"], 0.5: df["q50"], 0.9: df["q90"]}),
        "wape": wape(y, df["q50"]),
        "smape": smape(y, df["q50"]),
        "coverage_80": coverage(y, df["q10"], df["q90"]),
        "width_80": mean_width(df["q10"], df["q90"]),
        "bias": bias(y, df["q50"]),
    }
