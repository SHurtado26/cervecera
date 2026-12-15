"""Generador de ventas sintéticas con verdad conocida (Capa B).

Uso: python -m src.generator.simulate

Modelo de demanda por tienda i y semana t (log-lineal, binomial negativa):

    log μ_it = base_i + tendencia·años_t + Fourier(día del año)
               + Σ_k β_k,tipo(i) · x_kt                      (efectos de config/generator.yaml)
               + β_local · partido_Junior_de_local_en_la_localidad(i)_t   (scope venue_zone)
               + γ · exceso_calor_t²  + δ · lluvia_t·carnaval_t (mala especificación, D27)
               + 0 · placebo_t                                (variable sin efecto)
    demanda_it ~ BinomialNegativa(media μ_it, dispersión r_tipo)

Agotados (demanda censurada): el inventario de cada semana es
ceil(factor · media de las ventas OBSERVADAS de las 4 semanas anteriores). Si la demanda
supera el inventario, la venta observada es el inventario. El factor se ajusta por bisección
para que la proporción de semanas con agotado caiga en el rango objetivo de la configuración.

Salidas en data/synthetic/ (todas sintéticas):
stores, demand_true, sales_observed, effects_true, signals y generator_manifest.json.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime

import numpy as np
import pandas as pd

from src.config import ROOT, config_hash, load_config, validate_generator
from src.generator.calibration import calibrate_seasonality, fourier_value
from src.generator.stores import generate_stores

PROCESSED = ROOT / "data" / "processed"
SYNTHETIC = ROOT / "data" / "synthetic"


# ---------------------------------------------------------------- variables semanales
def weekly_drivers(cfg: dict) -> pd.DataFrame:
    """Variables exógenas reales de cada semana del periodo, en la forma que usa el generador."""
    w = pd.read_parquet(PROCESSED / "exog_weekly.parquet")
    start, end = pd.Timestamp(cfg["period"]["start"]), pd.Timestamp(cfg["period"]["end"])
    w = w[w["week_start"].between(start, end)].reset_index(drop=True)
    eff = cfg["effects"]
    out = pd.DataFrame({"week_start": w["week_start"]})
    out["heat_excess_c"] = (w["tmax_mean_c"] - eff["heat"]["threshold_c"]).clip(lower=0)
    out["rain"] = (w["precip_mm_week"] >= eff["rain"]["rainy_week_mm"]).astype(float)
    out["carnaval"] = w["carnaval_week"].astype(float)
    out["pre_carnaval"] = w["pre_carnaval_week"].astype(float)
    out["holiday"] = (w["holiday_week"] | w["bridge_week"]).astype(float)
    out["quincena"] = w["quincena_week"].astype(float)
    out["match"] = w["official_match_week"].astype(float)
    out["december"] = w["december_week"].astype(float)
    out["junior_match"] = w["junior_match_week"].astype(float)
    out["junior_final"] = w["junior_final_week"].astype(float)
    for zone in cfg["zones"]:
        out[f"junior_home_{zone}"] = w[f"junior_home_{zone}"].astype(float)
    out["years"] = (out["week_start"] - start).dt.days / 365.25
    out["doy_mid"] = (out["week_start"] + pd.to_timedelta(3, unit="D")).dt.day_of_year
    return out


EFFECT_DRIVER = {
    "heat": "heat_excess_c",
    "rain": "rain",
    "carnaval": "carnaval",
    "pre_carnaval": "pre_carnaval",
    "holiday": "holiday",
    "quincena": "quincena",
    "match": "match",
    "december": "december",
    "junior_match": "junior_match",
    "junior_final": "junior_final",
    "junior_home": "junior_home_{zone}",
}


def true_effects(cfg: dict) -> pd.DataFrame:
    """β verdaderos por efecto y tipo de tienda: β = ln(1 + effect_pct · multiplicador)."""
    rows = []
    for name, eff in cfg["effects"].items():
        zones = cfg["zones"] if eff.get("scope") == "venue_zone" else ["todas"]
        for stype, zone in ((t, z) for t in cfg["store_types"] for z in zones):
            mult = cfg["heterogeneity"].get(stype, {}).get(name, 1.0)
            pct = eff["effect_pct"] * mult
            rows.append(
                {
                    "effect": name,
                    "store_type": stype,
                    "zone": zone,
                    "driver": EFFECT_DRIVER[name].format(zone=zone),
                    "unit": "por °C sobre el umbral" if name == "heat" else "semana con el evento",
                    "effect_pct_config": eff["effect_pct"],
                    "multiplier": mult,
                    "effect_pct_true": pct,
                    "beta_log": float(np.log1p(pct)),
                    "status": eff["status"],
                    "source": eff["source"],
                }
            )
    ms = cfg["misspecification"]
    if ms["enabled"]:
        for stype in cfg["store_types"]:
            if ms["heat_nonlinear"]:
                rows.append(
                    {
                        "effect": "heat_squared",
                        "store_type": stype,
                        "zone": "todas",
                        "driver": "heat_excess_c^2",
                        "unit": "por (°C sobre el umbral)^2",
                        "effect_pct_config": ms["heat_quadratic_pct"],
                        "multiplier": 1.0,
                        "effect_pct_true": ms["heat_quadratic_pct"],
                        "beta_log": float(np.log1p(ms["heat_quadratic_pct"])),
                        "status": "mala_especificacion",
                        "source": "D27",
                    }
                )
            rows.append(
                {
                    "effect": "rain_x_carnaval",
                    "store_type": stype,
                    "zone": "todas",
                    "driver": "rain*carnaval",
                    "unit": "semana de Carnaval lluviosa",
                    "effect_pct_config": ms["rain_x_carnaval"],
                    "multiplier": 1.0,
                    "effect_pct_true": ms["rain_x_carnaval"],
                    "beta_log": float(np.log1p(ms["rain_x_carnaval"])),
                    "status": "mala_especificacion",
                    "source": "D27",
                }
            )
    for stype in cfg["store_types"]:
        rows.append(
            {
                "effect": "placebo",
                "store_type": stype,
                "zone": "todas",
                "driver": cfg["placebo"]["name"],
                "unit": "por desviación estándar",
                "effect_pct_config": cfg["placebo"]["effect_pct"],
                "multiplier": 1.0,
                "effect_pct_true": cfg["placebo"]["effect_pct"],
                "beta_log": float(np.log1p(cfg["placebo"]["effect_pct"])),
                "status": "placebo",
                "source": "D27",
            }
        )
    return pd.DataFrame(rows)


def log_mu(
    stores: pd.DataFrame,
    drivers: pd.DataFrame,
    effects: pd.DataFrame,
    cfg: dict,
    fourier_coefs: list[float],
    placebo: np.ndarray,
) -> np.ndarray:
    """Matriz tiendas × semanas con log μ."""
    s_type = stores["store_type"].to_numpy()
    out = np.repeat(stores["base_log"].to_numpy()[:, None], len(drivers), axis=1)

    common = np.log1p(cfg["trend"]["annual_pct"]) * drivers["years"].to_numpy()
    common = common + fourier_value(drivers["doy_mid"].to_numpy(), fourier_coefs)
    out += common[None, :]

    x = {c: drivers[c].to_numpy() for c in drivers.columns if c not in ("week_start",)}
    x["heat_excess_c^2"] = x["heat_excess_c"] ** 2
    x["rain*carnaval"] = x["rain"] * x["carnaval"]
    x[cfg["placebo"]["name"]] = placebo

    s_zone = stores["zone_id"].to_numpy() if "zone_id" in stores else None
    for _, e in effects.iterrows():
        mask = s_type == e["store_type"]
        if e.get("zone", "todas") != "todas":
            if s_zone is None:
                continue
            mask = mask & (s_zone == e["zone"])
        out[mask, :] += e["beta_log"] * x[e["driver"]][None, :]
    return out


# ---------------------------------------------------------------- demanda y censura
def draw_demand(mu: np.ndarray, dispersion: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Binomial negativa con media μ y varianza μ + μ²/r."""
    r = dispersion[:, None]
    p = r / (r + mu)
    return rng.negative_binomial(r, p)


def apply_censoring(
    demand: np.ndarray, expected_start: np.ndarray, factor: float, window: int
) -> tuple[np.ndarray, np.ndarray]:
    """Devuelve (ventas observadas, inventario). Política: factor · media móvil de ventas."""
    n_s, n_t = demand.shape
    sales = np.zeros_like(demand)
    inventory = np.zeros_like(demand)
    for t in range(n_t):
        if t < window:
            ref = expected_start  # arranque: la media esperada de la tienda
        else:
            ref = sales[:, t - window : t].mean(axis=1)
        inventory[:, t] = np.ceil(factor * ref)
        sales[:, t] = np.minimum(demand[:, t], inventory[:, t])
    return sales, inventory


def tune_safety_factor(
    demand: np.ndarray, expected_start: np.ndarray, window: int, target: tuple[float, float]
) -> tuple[float, float]:
    """Bisección del factor para que la proporción de semanas censuradas quede en el centro
    del rango objetivo. Devuelve (factor, proporción lograda)."""
    goal = sum(target) / 2
    lo, hi = 0.8, 3.0
    for _ in range(40):
        mid = (lo + hi) / 2
        sales, inv = apply_censoring(demand, expected_start, mid, window)
        share = float((demand > inv).mean())
        if share > goal:
            lo = mid
        else:
            hi = mid
    factor = (lo + hi) / 2
    sales, inv = apply_censoring(demand, expected_start, factor, window)
    return factor, float((demand > inv).mean())


# ---------------------------------------------------------------- orquestación
def frame_hash(*frames: pd.DataFrame) -> str:
    h = hashlib.sha256()
    for f in frames:
        h.update(pd.util.hash_pandas_object(f, index=False).values.tobytes())
    return h.hexdigest()[:12]


def run(cfg: dict | None = None, seed: int | None = None) -> dict[str, pd.DataFrame | dict]:
    cfg = cfg or load_config("generator")
    validate_generator(cfg)
    seed = seed if seed is not None else load_config("experiment")["seed"]
    ss = np.random.SeedSequence(seed)
    rng_stores, rng_placebo, rng_demand = (np.random.default_rng(s) for s in ss.spawn(3))

    cal = calibrate_seasonality(cfg["seasonality"]["fourier_terms"])
    stores = generate_stores(cfg, rng_stores)
    drivers = weekly_drivers(cfg)
    placebo = rng_placebo.standard_normal(len(drivers))
    effects = true_effects(cfg)

    lmu = log_mu(stores, drivers, effects, cfg, cal["fourier_coefs"], placebo)
    mu = np.exp(lmu)
    disp = stores["store_type"].map(cfg["noise"]["dispersion_by_type"]).to_numpy(dtype=float)
    demand = draw_demand(mu, disp, rng_demand)

    cens = cfg["censoring"]
    expected_start = mu[:, : cens["window_weeks"]].mean(axis=1)
    if cens["enabled"]:
        factor, share = tune_safety_factor(
            demand, expected_start, cens["window_weeks"], tuple(cens["target_stockout_share"])
        )
        sales, inventory = apply_censoring(demand, expected_start, factor, cens["window_weeks"])
    else:
        factor, share = float("nan"), 0.0
        sales, inventory = demand.copy(), np.full_like(demand, np.iinfo(np.int64).max)

    ids = stores["store_id"].to_numpy()
    weeks = drivers["week_start"].to_numpy()
    idx = pd.MultiIndex.from_product([ids, weeks], names=["store_id", "week_start"])
    demand_true = pd.DataFrame(
        {"mu": mu.ravel(), "demand": demand.ravel()}, index=idx
    ).reset_index()
    sales_observed = pd.DataFrame(
        {
            "sales": sales.ravel(),
            "inventory": inventory.ravel(),
            # Lo que vería una empresa real: vendió todo lo que tenía.
            "stockout_flag": (sales == inventory).ravel() & (inventory > 0).ravel(),
        },
        index=idx,
    ).reset_index()
    signals = pd.DataFrame({"week_start": weeks, cfg["placebo"]["name"]: placebo})

    manifest = {
        "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "origin": "SINTÉTICO: ventas generadas con efectos fijados en config/generator.yaml",
        "seed": seed,
        "generator_config_hash": config_hash("generator"),
        "n_stores": int(len(stores)),
        "n_weeks": int(len(drivers)),
        "period": [
            str(drivers["week_start"].min().date()),
            str(drivers["week_start"].max().date()),
        ],
        "stores_by_zone": stores["zone_id"].value_counts().sort_index().to_dict(),
        "stores_by_type": stores["store_type"].value_counts().sort_index().to_dict(),
        "safety_factor_tuned": factor,
        "censored_share_true": share,
        "stockout_flag_share_observed": float(sales_observed["stockout_flag"].mean()),
        "lost_sales_share": float(1 - sales.sum() / demand.sum()),
        "calibration": cal,
        "data_hash": frame_hash(sales_observed),
    }
    return {
        "stores": stores,
        "demand_true": demand_true,
        "sales_observed": sales_observed,
        "effects_true": effects,
        "signals": signals,
        "manifest": manifest,
    }


def main() -> int:
    out = run()
    SYNTHETIC.mkdir(parents=True, exist_ok=True)
    for name in ("stores", "demand_true", "sales_observed", "effects_true", "signals"):
        out[name].to_parquet(SYNTHETIC / f"{name}.parquet", index=False)
    (SYNTHETIC / "generator_manifest.json").write_text(
        json.dumps(out["manifest"], ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    m = out["manifest"]
    print(f"tiendas: {m['n_stores']}  semanas: {m['n_weeks']}  periodo: {m['period']}")
    print(f"factor de seguridad ajustado: {m['safety_factor_tuned']:.3f}")
    print(f"semanas censuradas (verdad): {m['censored_share_true']:.3f}")
    print(f"semanas con agotado visible: {m['stockout_flag_share_observed']:.3f}")
    print(f"ventas perdidas: {m['lost_sales_share']:.3%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
