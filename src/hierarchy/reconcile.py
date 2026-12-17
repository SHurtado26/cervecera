"""Pronósticos coherentes tienda → localidad → ciudad por trayectorias (Fase 6).

Uso: python -m src.hierarchy.reconcile   (requiere outputs/quantile de la Fase 5)

Los cuantiles no se suman: el P90 de la ciudad no es la suma de los P90 de las tiendas. Lo que sí
se suma son escenarios. Para cada origen y horizonte:

1. Cada tienda tiene su rango calibrado P10-P50-P90 (Fase 5). Se convierte en una distribución
   completa interpolando linealmente entre los tres cuantiles y extendiendo las colas con la
   misma pendiente (piso en cero).
2. La dependencia entre tiendas sale de sus errores pasados: en las 26 semanas de calibración de
   ese origen (los 8 horizontes, 208 fechas) se calcula el PIT de cada tienda, es decir en qué
   cuantil de su propio pronóstico cayó lo que pasó. Cada fecha da un vector de 300 PIT que
   conserva cómo fallaron juntas (cópula empírica, como el Schaake shuffle de Clark et al. 2004).
3. Escenario k: la tienda s vale F_s^{-1}(PIT[k, s]). Localidad y ciudad son la suma de sus tiendas
   en cada escenario, y sus cuantiles salen de los 208 escenarios. Todo nivel es coherente por
   construcción: es la misma trayectoria sumada.
4. Choque común (decisión del autor, D51): la cópula de la calibración casi no ve los choques que
   mueven a toda la ciudad a la vez, y el rango de la ciudad quedó estrecho (cubría 67 %). Cada
   escenario k se multiplica entero por exp(σ·z_k), con z_k normal estándar común a todas las
   tiendas. σ es el menor valor de una grilla con el que la suma de la ciudad cubre al menos el
   80 % en las semanas de calibración de ese origen. Multiplicar todas las tiendas por el mismo
   factor mantiene la coherencia: cada nivel sigue siendo la suma de las mismas trayectorias.

Modelos: "choque" (cópula + choque común, el principal), "copula" (sin choque).
Contrastes: "independiente" (los PIT de cada tienda se barajan por separado: supone que las
tiendas no se mueven juntas) y "suma" (sumar P10, P50 y P90 de las tiendas: supone que todas
fallan a la vez). Salidas: outputs/hierarchy/forecasts.parquet (no se sube) y metrics.csv.
"""

from __future__ import annotations

import sys
import time

import numpy as np
import pandas as pd

from src.config import ROOT, load_config
from src.models.baselines import metrics_table

Q = ROOT / "outputs" / "quantile"
OUT = ROOT / "outputs" / "hierarchy"
TAUS = np.array([0.1, 0.5, 0.9])
PIT_CLIP = (0.005, 0.995)
BASE_MODELS = ("lgbm_venta_cqr", "lgbm_demanda_cqr")
SIGMA_GRID = np.round(np.arange(0.0, 0.301, 0.005), 3)


def quantile_fn(q: np.ndarray, u: np.ndarray) -> np.ndarray:
    """F^{-1}(u) por interpolación lineal de (0.1, P10), (0.5, P50), (0.9, P90).

    q: (..., 3) cuantiles; u: misma forma que q[..., 0]. Las colas siguen la pendiente del tramo
    vecino. Resultado no negativo.
    """
    q10, q50, q90 = q[..., 0], q[..., 1], q[..., 2]
    s_lo = (q50 - q10) / 0.4
    s_hi = (q90 - q50) / 0.4
    out = np.where(u <= 0.5, q50 - (0.5 - u) * s_lo, q50 + (u - 0.5) * s_hi)
    return np.clip(out, 0, None)


def pit(q: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Inversa de quantile_fn: en qué cuantil del pronóstico cayó y."""
    q10, q50, q90 = q[..., 0], q[..., 1], q[..., 2]
    s_lo = (q50 - q10) / 0.4
    s_hi = (q90 - q50) / 0.4
    with np.errstate(divide="ignore", invalid="ignore"):
        lo = 0.5 - (q50 - y) / s_lo
        hi = 0.5 + (y - q50) / s_hi
    u = np.where(y <= q50, np.where(s_lo > 0, lo, 0.5), np.where(s_hi > 0, hi, 0.5))
    return np.clip(np.nan_to_num(u, nan=0.5), *PIT_CLIP)


def pit_templates(cal: pd.DataFrame, store_ids: np.ndarray) -> np.ndarray:
    """Matriz (fechas × tiendas) de PIT de las semanas de calibración de un origen y modelo."""
    u = pit(cal[["q10", "q50", "q90"]].to_numpy(), cal["y_target"].to_numpy(float))
    t = cal.assign(u=u).pivot_table(index=["horizon", "week_start"], columns="store_id", values="u")
    return t[store_ids].to_numpy()


def aggregate(samples: np.ndarray, groups: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """samples (K, S) -> cuantiles (3,) de la suma de cada grupo de tiendas."""
    return {g: np.quantile(samples[:, idx].sum(axis=1), TAUS) for g, idx in groups.items()}


def common_normals(k: int, rng: np.random.Generator) -> np.ndarray:
    """k normales estándar estratificadas (cuantiles (i + 0.5)/k) en orden aleatorio."""
    from scipy.stats import norm

    return rng.permutation(norm.ppf((np.arange(k) + 0.5) / k))


def calibrate_sigma(cal: pd.DataFrame, U: np.ndarray, z: np.ndarray, store_ids, coverage: float):
    """σ mínimo con el que la ciudad cubre `coverage` en las semanas de calibración.

    Para cada fecha de calibración d se simulan escenarios de la ciudad con los PIT de las
    demás fechas (se deja fuera d) y se mira si la suma observada cae en su P10-P90.
    """
    qd = cal.pivot_table(
        index=["horizon", "week_start"], columns="store_id", values=["q10", "q50", "q90"]
    )
    yd = cal.pivot_table(index=["horizon", "week_start"], columns="store_id", values="y_target")
    q = np.stack([qd[c][store_ids].to_numpy() for c in ("q10", "q50", "q90")], axis=2)  # (D, S, 3)
    y_city = yd[store_ids].to_numpy().sum(axis=1)
    D = len(y_city)
    inside = np.zeros((len(SIGMA_GRID), D), dtype=bool)
    keep = np.ones(len(U), dtype=bool)
    for d in range(D):
        keep[:] = True
        keep[d] = False
        city = quantile_fn(q[d][None, :, :], U[keep]).sum(axis=1)  # (K-1,)
        zz = z[keep]
        paths = city[None, :] * np.exp(SIGMA_GRID[:, None] * zz[None, :])  # (G, K-1)
        lo, hi = np.quantile(paths, [0.1, 0.9], axis=1)
        inside[:, d] = (y_city[d] >= lo) & (y_city[d] <= hi)
    cov = inside.mean(axis=1)
    ok = np.flatnonzero(cov >= coverage)
    i = ok[0] if len(ok) else len(SIGMA_GRID) - 1
    return float(SIGMA_GRID[i]), float(cov[0]), float(cov[i])


def run(seed: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    fc = pd.read_parquet(Q / "forecasts.parquet")
    cal = pd.read_parquet(Q / "calibration_forecasts.parquet")
    stores = pd.read_parquet(ROOT / "data" / "synthetic" / "stores.parquet").sort_values("store_id")
    store_ids = stores["store_id"].to_numpy()
    zones = stores["zone_id"].to_numpy()
    groups = {z: np.flatnonzero(zones == z) for z in sorted(set(zones))}
    groups["barranquilla"] = np.arange(len(store_ids))
    rng = np.random.default_rng(seed)
    coverage = load_config("experiment")["calibration"]["nominal_coverage"]
    rows, sigmas = [], []
    for base in BASE_MODELS:
        f = fc[fc["model"] == base]
        c = cal[cal["model"] == base]
        for origin, fo in f.groupby("origin"):
            co = c[c["origin"] == origin]
            U = pit_templates(co, store_ids)
            U_ind = np.column_stack([rng.permutation(U[:, s]) for s in range(U.shape[1])])
            z = common_normals(len(U), rng)
            sigma, cov0, cov1 = calibrate_sigma(co, U, z, store_ids, coverage)
            sigmas.append({"model": base, "origin": origin, "sigma": sigma,
                           "cobertura_calibracion_sin_choque": cov0,
                           "cobertura_calibracion_con_choque": cov1})  # fmt: skip
            shock = np.exp(sigma * z)[:, None]
            for h, g in fo.groupby("horizon"):
                g = g.set_index("series_id").loc[store_ids]
                q = g[["q10", "q50", "q90"]].to_numpy()
                week = g["week_start"].iloc[0]
                truth = {k: (g["y_obs"].to_numpy()[idx].sum(), g["y_true"].to_numpy()[idx].sum())
                         for k, idx in groups.items()}  # fmt: skip
                paths = quantile_fn(q[None, :, :], U)
                variants = {
                    "choque": aggregate(paths * shock, groups),
                    "copula": aggregate(paths, groups),
                    "independiente": aggregate(quantile_fn(q[None, :, :], U_ind), groups),
                    "suma": {k: q[idx].sum(axis=0) for k, idx in groups.items()},
                }
                for v, res in variants.items():
                    for k, qq in res.items():
                        rows.append({
                            "level": "ciudad" if k == "barranquilla" else "localidad",
                            "series_id": k, "model": f"{v}_{base}", "origin": origin,
                            "horizon": h, "week_start": week,
                            "q10": qq[0], "q50": qq[1], "q90": qq[2],
                            "y_obs": truth[k][0], "y_true": truth[k][1],
                        })  # fmt: skip
    return pd.DataFrame(rows), pd.DataFrame(sigmas)


def dependence_summary() -> pd.DataFrame:
    """Correlación media entre tiendas de los PIT (en escala normal), por origen y localidad."""
    from scipy.stats import norm

    cal = pd.read_parquet(Q / "calibration_forecasts.parquet")
    cal = cal[cal["model"] == "lgbm_venta_cqr"]
    stores = pd.read_parquet(ROOT / "data" / "synthetic" / "stores.parquet").sort_values("store_id")
    ids, zones = stores["store_id"].to_numpy(), stores["zone_id"].to_numpy()
    out = []
    for origin, c in cal.groupby("origin"):
        Z = norm.ppf(pit_templates(c, ids))
        C = np.corrcoef(Z, rowvar=False)
        off = ~np.eye(len(ids), dtype=bool)
        same = zones[:, None] == zones[None, :]
        out.append({"origin": origin, "todas": C[off].mean(),
                    "misma localidad": C[off & same].mean(),
                    "distinta localidad": C[off & ~same].mean()})  # fmt: skip
    return pd.DataFrame(out)


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    fc, sig = run(load_config("experiment")["seed"])
    fc.to_parquet(OUT / "forecasts.parquet", index=False)
    sig.to_csv(OUT / "common_shock.csv", index=False, float_format="%.4f", lineterminator="\n")
    m = metrics_table(fc)
    m.to_csv(OUT / "metrics.csv", index=False, float_format="%.6f", lineterminator="\n")
    dep = dependence_summary()
    dep.to_csv(OUT / "dependence.csv", index=False, float_format="%.4f", lineterminator="\n")
    print(f"listo en {time.time() - t0:.0f} s")
    sel = (m["horizons"] == "1-8") & (m["target"] == "venta_observada")
    print(m[sel].sort_values(["level", "pinball"])[["level", "model", "pinball", "coverage_80"]]
          .to_string())  # fmt: skip
    print(dep.mean(numeric_only=True).round(3).to_string())
    print(
        sig.groupby("model")[
            ["sigma", "cobertura_calibracion_sin_choque", "cobertura_calibracion_con_choque"]
        ]
        .mean()
        .round(3)
        .to_string()
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
