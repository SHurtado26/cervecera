"""Cuántas cajas despachar a cada tienda: regla por cuantiles frente a la práctica actual (Fase 8).

Cada semana se despacha Q cajas a cada tienda; la demanda verdadera es D (se conoce porque los
datos son sintéticos). Lo que no alcanza es venta perdida; lo que sobra, sobrante.

    costo = c_corto · max(D - Q, 0) + c_sobra · max(Q - D, 0)

Costos en unidades relativas (D57): c_sobra = 1 y c_corto = r, con r = 4 en la base (perder la
venta de una caja cuesta 4 veces lo que cuesta que sobre una) y r de 2 a 9 como sensibilidad.
Son supuestos, no cifras de una empresa.

Políticas:
- práctica actual: Q = techo(k · media de la venta de las 4 semanas anteriores). Es la regla con
  que el generador fijó el inventario (k = 1,684 lo deja en 12,7 % de semanas agotadas);
- regla por cuantiles: Q = techo(percentil τ del pronóstico de la semana), con la distribución
  interpolada entre P10, P50 y P90 como en la Fase 6. La teoría del vendedor de periódicos dice
  que el τ que minimiza el costo esperado es r / (1 + r) (0,8 con r = 4).

H8 (pre-registro): con el mismo nivel de servicio (fill rate = demanda atendida / demanda
verdadera, D58), costo total al menos 10 % menor que la práctica actual. Simplificación: la
venta histórica que usa la práctica actual es la observada; con otra política habría sido otra.

Uso: python -m src.decision.dispatch   (requiere outputs/decision/weekly_forecasts.parquet)
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from src.config import ROOT, load_config
from src.hierarchy.reconcile import quantile_fn
from src.models.features import load_sales

OUT = ROOT / "outputs" / "decision"
RATIOS = [2, 3, 4, 6, 9]
BASE_RATIO = 4
K_GRID = np.round(np.arange(0.8, 3.001, 0.01), 2)
TAU_GRID = np.round(np.arange(0.05, 0.996, 0.005), 3)


def outcomes(q: np.ndarray, d: np.ndarray) -> dict[str, float]:
    short = np.maximum(d - q, 0).sum()
    over = np.maximum(q - d, 0).sum()
    return {"fill_rate": 1 - short / d.sum(), "corto": float(short), "sobrante": float(over),
            "semanas_agotadas": float(np.mean(d > q)), "despachado": float(q.sum())}  # fmt: skip


def cost(o: dict[str, float], r: float) -> float:
    return r * o["corto"] + o["sobrante"]


def ma4_reference(weeks: pd.Series, stores: pd.Series) -> np.ndarray:
    """Media de la venta observada de las 4 semanas anteriores, por fila (tienda, semana)."""
    st, m = load_sales()
    sales = pd.DataFrame(m["sales"], index=m["weeks"], columns=st["store_id"])
    ref = sales.rolling(4).mean().shift(1)
    return ref.stack().reindex(pd.MultiIndex.from_arrays([weeks, stores])).to_numpy()


class Policies:
    """Despachos de cada política sobre las mismas filas (tienda, semana)."""

    def __init__(self, fc: pd.DataFrame):
        base = fc[fc["model"] == "lgbm_demanda_cqr"].sort_values(["week_start", "store_id"])
        self.keys = base[["store_id", "week_start"]].reset_index(drop=True)
        self.d = base["y_true"].to_numpy(float)
        self.ref = ma4_reference(base["week_start"], base["store_id"])
        self.q = {}
        for name, g in fc.groupby("model"):
            g = g.set_index(["store_id", "week_start"]).loc[
                pd.MultiIndex.from_frame(self.keys)
            ]  # fmt: skip
            self.q[name] = g[["q10", "q50", "q90"]].to_numpy()

    def practice(self, k: float) -> np.ndarray:
        return np.ceil(k * self.ref)

    def quantile(self, model: str, tau: float) -> np.ndarray:
        q = self.q[model]
        return np.ceil(quantile_fn(q, np.full(len(q), tau)))

    def frontier(self) -> pd.DataFrame:
        rows = [{"policy": "practica_actual", "param": k, **outcomes(self.practice(k), self.d)}
                for k in K_GRID]  # fmt: skip
        for model in self.q:
            rows += [{"policy": model, "param": t, **outcomes(self.quantile(model, t), self.d)}
                     for t in TAU_GRID]  # fmt: skip
        return pd.DataFrame(rows)


def match_fill(front: pd.DataFrame, policy: str, target: float) -> pd.Series:
    """La fila de la política con el fill rate más cercano a target (por encima si empata)."""
    f = front[front["policy"] == policy]
    above = f[f["fill_rate"] >= target]
    return above.loc[above["fill_rate"].idxmin()] if len(above) else f.loc[f["fill_rate"].idxmax()]


def compare(front: pd.DataFrame, k0: float) -> pd.DataFrame:
    """Para cada r: (a) igual fill rate que la práctica actual con k0; (b) cada una en su óptimo."""
    pa = front[front["policy"] == "practica_actual"]
    now = pa.loc[(pa["param"] - k0).abs().idxmin()]
    rows = []
    for r in RATIOS:
        for model in ("lgbm_demanda_cqr", "lgbm_venta_cqr"):
            m = match_fill(front, model, now["fill_rate"])
            f = front[front["policy"] == model]
            tau_star = r / (1 + r)
            opt_q = f.loc[(f["param"] - tau_star).abs().idxmin()]
            opt_pa = pa.loc[(r * pa["corto"] + pa["sobrante"]).idxmin()]
            rows.append(
                {
                    "ratio": r,
                    "model": model,
                    "k_actual": now["param"],
                    "fill_actual": now["fill_rate"],
                    "costo_actual": cost(now, r),
                    "tau_igual_fill": m["param"],
                    "fill_regla": m["fill_rate"],
                    "costo_regla": cost(m, r),
                    "ahorro_igual_fill": 1 - cost(m, r) / cost(now, r),
                    "sobrante_actual": now["sobrante"],
                    "sobrante_regla": m["sobrante"],
                    "k_optimo": opt_pa["param"],
                    "costo_actual_optimo": cost(opt_pa, r),
                    "tau_teorico": tau_star,
                    "costo_regla_teorica": cost(opt_q, r),
                    "fill_regla_teorica": opt_q["fill_rate"],
                    "ahorro_vs_optimo_actual": 1 - cost(opt_q, r) / cost(opt_pa, r),
                }
            )
    return pd.DataFrame(rows)


def bootstrap_saving(pol: Policies, k: float, model: str, tau: float, r: float, n=2000, seed=0):
    """Intervalo del 90 % del ahorro, remuestreando semanas completas."""
    weeks = pol.keys["week_start"].to_numpy()
    uw, idx = np.unique(weeks, return_inverse=True)
    qa, qb = pol.practice(k), pol.quantile(model, tau)
    ca = r * np.maximum(pol.d - qa, 0) + np.maximum(qa - pol.d, 0)
    cb = r * np.maximum(pol.d - qb, 0) + np.maximum(qb - pol.d, 0)
    wa, wb = np.bincount(idx, ca), np.bincount(idx, cb)
    rng = np.random.default_rng(seed)
    s = rng.integers(0, len(uw), (n, len(uw)))
    sav = 1 - wb[s].sum(1) / wa[s].sum(1)
    return float(1 - wb.sum() / wa.sum()), *np.quantile(sav, [0.05, 0.95])


def by_week_type(pol: Policies, k: float, tau: float) -> pd.DataFrame:
    w = pd.read_parquet(ROOT / "data" / "processed" / "exog_weekly.parquet").set_index("week_start")
    kind = pd.Series(np.select([w["carnaval_week"], w["december_week"]], ["Carnaval", "diciembre"],
                               "resto del año"), index=w.index)  # fmt: skip
    t = kind.reindex(pol.keys["week_start"]).to_numpy()
    rows = []
    for name, q in (("practica_actual", pol.practice(k)),
                    ("lgbm_demanda_cqr", pol.quantile("lgbm_demanda_cqr", tau))):  # fmt: skip
        for typ in ("Carnaval", "diciembre", "resto del año"):
            s = t == typ
            rows.append({"policy": name, "tipo": typ, **outcomes(q[s], pol.d[s])})
    return pd.DataFrame(rows)


def main() -> int:
    fc = pd.read_parquet(OUT / "weekly_forecasts.parquet")
    pol = Policies(fc)
    front = pol.frontier()
    front.to_csv(OUT / "frontier.csv", index=False, float_format="%.6f", lineterminator="\n")
    man = json.loads((ROOT / "data" / "synthetic" / "generator_manifest.json").read_text("utf-8"))
    k0 = round(man["safety_factor_tuned"], 2)
    comp = compare(front, k0)
    comp.to_csv(OUT / "comparison.csv", index=False, float_format="%.6f", lineterminator="\n")
    base = comp[(comp["ratio"] == BASE_RATIO) & (comp["model"] == "lgbm_demanda_cqr")].iloc[0]
    est, lo, hi = bootstrap_saving(pol, k0, "lgbm_demanda_cqr", base["tau_igual_fill"],
                                   BASE_RATIO, seed=load_config("experiment")["seed"])  # fmt: skip
    h8 = {
        "ratio": BASE_RATIO,
        "k_actual": k0,
        "fill_actual": base["fill_actual"],
        "tau_igual_fill": base["tau_igual_fill"],
        "fill_regla": base["fill_regla"],
        "ahorro": est,
        "ahorro_lo90": lo,
        "ahorro_hi90": hi,
        "cumple_h8": bool(est >= 0.10),
    }
    (OUT / "h8.json").write_text(json.dumps(h8, ensure_ascii=False, indent=2) + "\n", "utf-8")
    wt = by_week_type(pol, k0, base["tau_igual_fill"])
    wt.to_csv(OUT / "by_week_type.csv", index=False, float_format="%.6f", lineterminator="\n")
    print(json.dumps(h8, indent=1))
    print(comp.round(3).to_string())
    print(wt.round(3).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
