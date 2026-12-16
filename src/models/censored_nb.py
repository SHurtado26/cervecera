"""Binomial negativa con demanda censurada por agotados (Fase 5, decisión del autor D45).

Modelo:   D_it ~ NB(media μ_it, dispersión α_tipo),   log μ_it = a_i + x_it·b
Se observa V_it = min(D_it, inventario_it). En las semanas con agotado (venta = inventario) solo se
sabe que D_it >= inventario_it.

Ajuste por EM aproximado: se reemplaza cada semana agotada por E[D | D >= c] con los parámetros
actuales, se reajusta la NB y se repite. Para la NB con media μ y tamaño r = 1/α:

    E[D · 1(D >= c)] = μ · P(NB(r + 1, p) >= c - 1),   p = r / (r + μ)

(identidad k·pmf(k; r, p) = μ·pmf(k - 1; r + 1, p)). La NB se ajusta por IRLS con efecto fijo
por tienda (backfitting: b por mínimos cuadrados ponderados, a_i como promedio ponderado). La
dispersión se estima por momentos para cada tipo de tienda. Al imputar con la media
condicional, la varianza de las semanas agotadas queda subestimada: α sale algo bajo.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.stats import nbinom


@dataclass
class NBFit:
    coef: np.ndarray  # b, uno por columna de X
    store_fe: np.ndarray  # a_i
    alpha: np.ndarray  # dispersión por tienda (según su tipo)
    cols: list[str]
    n_iter: int

    def mu(self, X: np.ndarray) -> np.ndarray:
        """X: (semanas, tiendas, k) -> μ (semanas, tiendas)."""
        return np.exp(self.store_fe[None, :] + X @ self.coef)

    def quantiles(self, X: np.ndarray, qs=(0.1, 0.5, 0.9)) -> list[np.ndarray]:
        mu = self.mu(X)
        r = 1 / self.alpha[None, :]
        p = r / (r + mu)
        return [nbinom.ppf(q, r, p) for q in qs]


def conditional_mean(mu: np.ndarray, alpha: np.ndarray, c: np.ndarray) -> np.ndarray:
    """E[D | D >= c] para D ~ NB(μ, α); c >= 1."""
    r = 1 / alpha
    p = r / (r + mu)
    num = mu * nbinom.sf(c - 2, r + 1, p)
    den = nbinom.sf(c - 1, r, p)
    out = np.where(den > 1e-12, num / np.maximum(den, 1e-300), c)
    return np.maximum(out, c)


def _fit_nb(y, X, alpha, b0, a0, inner=25, tol=1e-7):
    """IRLS con efecto fijo por tienda; y (T, S), X (T, S, k), alpha (S,)."""
    T, S, k = X.shape
    b, a = b0.copy(), a0.copy()
    Xf = X.reshape(-1, k)
    for _ in range(inner):
        eta = a[None, :] + X @ b
        mu = np.exp(eta)
        w = mu / (1 + alpha[None, :] * mu)
        z = eta + (y - mu) / mu
        # a_i dado b
        a = (w * (z - X @ b)).sum(0) / w.sum(0)
        # b dado a
        r = (z - a[None, :]).ravel()
        wf = w.ravel()
        XtW = Xf.T * wf
        b_new = np.linalg.solve(XtW @ Xf + 1e-8 * np.eye(k), XtW @ r)
        if np.max(np.abs(b_new - b)) < tol:
            b = b_new
            break
        b = b_new
    return b, a


def _alpha_by_type(y, mu, types):
    """Dispersión por momentos, por tipo de tienda: E[(y - μ)² - μ] = α μ²."""
    out = np.empty(len(types))
    for t in np.unique(types):
        s = types == t
        num = ((y[:, s] - mu[:, s]) ** 2 - mu[:, s]).sum()
        den = (mu[:, s] ** 2).sum()
        out[s] = np.clip(num / den, 1e-3, 5.0)
    return out


def fit_censored_nb(
    sales: np.ndarray,
    inventory: np.ndarray,
    censored: np.ndarray,
    X: np.ndarray,
    cols: list[str],
    store_types: np.ndarray,
    max_iter: int = 30,
    tol: float = 1e-4,
) -> tuple[NBFit, np.ndarray]:
    """Ajusta la NB censurada. Devuelve el ajuste y la demanda imputada (T, S)."""
    cens = censored.astype(bool)
    y = sales.astype(float).copy()
    k = X.shape[2]
    b = np.zeros(k)
    a = np.log(sales.mean(0) + 0.5)
    alpha = np.full(sales.shape[1], 0.1)
    n_iter = 0
    for _ in range(max_iter):
        n_iter += 1
        b_old = b.copy()
        b, a = _fit_nb(y, X, alpha, b, a)
        mu = np.exp(a[None, :] + X @ b)
        alpha = _alpha_by_type(y, mu, store_types)
        y = sales.astype(float).copy()
        al = np.broadcast_to(alpha[None, :], mu.shape)
        y[cens] = conditional_mean(mu[cens], al[cens], inventory[cens].astype(float))
        if np.max(np.abs(b - b_old)) < tol:
            break
    return NBFit(coef=b, store_fe=a, alpha=alpha, cols=list(cols), n_iter=n_iter), y
