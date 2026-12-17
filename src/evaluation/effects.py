"""Recuperación de los efectos verdaderos con intervalos del 90 % (Fase 7, hipótesis H4, H5, H6).

Se ajusta la binomial negativa censurada de la Fase 5 con las 365 semanas (2019-2025). La única
diferencia de diseño: en vez de "partido de local en mi localidad" entra "semana con partido de
local del Junior" multiplicada por cada localidad (5 columnas). Así el modelo no sabe dónde está
el estadio y tiene que encontrarlo (H6).

Intervalos (D54): errores estándar robustos agrupados por semana. Todas las tiendas comparten la
misma semana (calendario, clima), y si tuvieran un choque común sin modelar, tratar las 109.500
observaciones como independientes daría intervalos demasiado estrechos. En estos datos salen casi
iguales a los ingenuos (el generador no tiene choque semanal común); se usan por precaución.
El efecto fijo de cada tienda se elimina del cálculo por partición de la matriz. Los puntajes
de las semanas agotadas,
evaluados en la demanda imputada E[D | D >= c], son exactamente los de la verosimilitud censurada
(propiedad del EM); la matriz de información sí trata esas semanas como observadas, así que los
intervalos quedan levemente estrechos (12,7 % de semanas agotadas).

Uso: python -m src.evaluation.effects   -> outputs/validation/effects.csv
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import norm

from src.config import ROOT, load_config
from src.models.censored_nb import NBFit, fit_censored_nb
from src.models.features import load_sales, past_covariates, week_table

SYNTHETIC = ROOT / "data" / "synthetic"
Z90 = norm.ppf(0.95)

# Los 10 efectos principales de H4 (variable del modelo -> efecto del generador).
MAIN_EFFECTS = {
    "heat_excess_obs": "heat", "rain_obs": "rain", "carnaval": "carnaval",
    "pre_carnaval": "pre_carnaval", "holiday": "holiday", "quincena": "quincena",
    "match": "match", "junior_match": "junior_match", "junior_final": "junior_final",
    "december": "december",
}  # fmt: skip


def effects_design(weeks: pd.DatetimeIndex, stores: pd.DataFrame):
    """Diseño de la Fase 5 con el partido de local del Junior abierto por localidad."""
    X, cols = past_covariates(weeks, stores)
    W = week_table(weeks)
    home = W[[c for c in W.columns if c.startswith("junior_home_")]].to_numpy().max(axis=1)
    j = cols.index("junior_home_own")
    keep = [i for i in range(len(cols)) if i != j]
    X, cols = X[:, :, keep], [cols[i] for i in keep]
    zone = stores["zone_id"].to_numpy()
    extra = [home[:, None] * (zone == z)[None, :] for z in sorted(set(zone))]
    X = np.concatenate([X, np.stack(extra, axis=2)], axis=2)
    cols += [f"junior_home:{z}" for z in sorted(set(zone))]
    return X, cols


def cluster_se(fit: NBFit, y: np.ndarray, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(se agrupado por semana, se ingenuo) de los coeficientes; el efecto fijo se perfila."""
    mu = fit.mu(X)
    al = fit.alpha[None, :]
    w = mu / (1 + al * mu)  # información por observación (enlace log)
    r = (y - mu) / (1 + al * mu)  # puntaje por observación, sin x
    h = w.sum(0)  # (S,) información de cada efecto fijo
    c = np.einsum("ts,tsk->sk", w, X)  # (S, k) cruce efecto fijo - coeficientes
    xt = X - (c / h[:, None])[None, :, :]  # x menos su proyección en el efecto fijo
    H = np.einsum("ts,tsk,tsl->kl", w, xt, xt)
    Hinv = np.linalg.inv(H)
    g = np.einsum("ts,tsk->tk", r, xt)  # puntaje de cada semana (suma de tiendas)
    meat = g.T @ g
    T = len(g)
    V = Hinv @ meat @ Hinv * T / (T - 1)
    return np.sqrt(np.diag(V)), np.sqrt(np.diag(Hinv))


def truth_table() -> pd.DataFrame:
    """Coeficiente verdadero (escala log) de cada variable del diseño, para tiendas de barrio."""
    t = pd.read_parquet(SYNTHETIC / "effects_true.parquet")
    b = t[t["store_type"] == "barrio"]
    beta = {}
    for var, eff in MAIN_EFFECTS.items():
        base = b[(b["effect"] == eff) & (b["zone"] == "todas")]["beta_log"].item()
        beta[var] = base
        for st in ("estadero", "minimercado"):
            v = t[(t["effect"] == eff) & (t["store_type"] == st) & (t["zone"] == "todas")]
            beta[f"{var}:{st}"] = v["beta_log"].item() - base
    beta["placebo"] = 0.0
    home = b[b["effect"] == "junior_home"].set_index("zone")["beta_log"]
    W = week_table(load_sales()[1]["weeks"])
    any_home = W[[c for c in W.columns if c.startswith("junior_home_")]].to_numpy().max(axis=1)
    for z in home.index:
        # el verdadero solo actúa en las semanas con partido en el estadio de esa localidad:
        # por localidad se espera la fracción de partidos de local jugados allí
        share = W[f"junior_home_{z}"].sum() / any_home.sum()
        beta[f"junior_home:{z}"] = home[z] * share
    return pd.Series(beta, name="beta_true").rename_axis("variable").reset_index()


def estimate() -> pd.DataFrame:
    stores, m = load_sales()
    X, cols = effects_design(m["weeks"], stores)
    mcfg = load_config("models")["censored_nb"]
    fit, y = fit_censored_nb(
        m["sales"], m["inventory"], m["stockout_flag"], X, cols,
        stores["store_type"].to_numpy(), max_iter=mcfg["max_iter"], tol=mcfg["tol"],
    )  # fmt: skip
    se, se_naive = cluster_se(fit, y, X)
    out = pd.DataFrame({"variable": cols, "coef": fit.coef, "se": se, "se_ingenuo": se_naive})
    out["lo90"], out["hi90"] = out["coef"] - Z90 * out["se"], out["coef"] + Z90 * out["se"]
    out = out.merge(truth_table(), on="variable", how="left")
    out["contiene_verdad"] = (out["lo90"] <= out["beta_true"]) & (out["beta_true"] <= out["hi90"])
    out["contiene_cero"] = (out["lo90"] <= 0) & (0 <= out["hi90"])
    return out


def main() -> int:
    out_dir = ROOT / "outputs" / "validation"
    out_dir.mkdir(parents=True, exist_ok=True)
    e = estimate()
    e.to_csv(out_dir / "effects.csv", index=False, float_format="%.6f", lineterminator="\n")
    main_e = e[e["variable"].isin(MAIN_EFFECTS)]
    cols = ["variable", "beta_true", "coef", "lo90", "hi90", "contiene_verdad"]
    print(main_e[cols].round(4).to_string())
    print("H4:", int(main_e["contiene_verdad"].sum()), "de 10")
    print(e[e["variable"].str.startswith(("placebo", "junior_home"))][[*cols, "contiene_cero"]]
          .round(4).to_string())  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
