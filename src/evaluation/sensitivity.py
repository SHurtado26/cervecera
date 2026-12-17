"""Análisis de sensibilidad: ¿las conclusiones dependen de los supuestos del generador? (Fase 7)

Se regeneran los datos sintéticos cambiando un supuesto a la vez, con la misma semilla, y se
repite la evaluación en 6 de los 12 orígenes (uno sí y uno no: 2025-02-03 ... 2025-11-10, que
incluyen Carnaval y diciembre). Decisión del autor (D56).

Escenarios:
- base: los datos del proyecto (se reutilizan los resultados de las Fases 4, 5 y 7);
- efectos_x0.5 y efectos_x1.5: todos los efectos de calendario y clima a la mitad o 1,5 veces;
- agotados_5 y agotados_25: el inventario se ajusta para que se agote el 5 % o el 25 % de las
  semanas (base: 12,7 %);
- ruido_x1.5: la sobredispersión de la binomial negativa 1,5 veces más grande en desviación
  (el tamaño r de cada tipo de tienda se divide por 2,25).

Para cada escenario: pinball del modelo frente a AutoTheta y la media de 4 semanas (H1), prueba
de Diebold-Mariano con Holm por localidad, cobertura (H2), sesgo en Carnaval y diciembre con y sin
corrección de agotados (H3), recuperación de efectos (H4), placebo (H5) y Junior de local (H6).

Uso: python -m src.evaluation.sensitivity [escenario ...]   (cada escenario tarda ~30 min)
"""

from __future__ import annotations

import copy
import json
import sys
import time

import numpy as np
import pandas as pd

from src.config import ROOT, load_config
from src.evaluation import effects as eff_mod
from src.evaluation.dm import dm_table, loss_differentials
from src.evaluation.metrics import summarize
from src.generator import simulate
from src.models import baselines, features, quantile

OUT = ROOT / "outputs" / "validation" / "sensitivity"
ORIGIN_IDX = [1, 3, 5, 7, 9, 11]
CALENDAR_EFFECTS = [
    "heat", "rain", "carnaval", "pre_carnaval", "holiday", "quincena", "match",
    "junior_match", "junior_final", "junior_home", "december",
]  # fmt: skip


def scenario_config(name: str) -> dict:
    cfg = copy.deepcopy(load_config("generator"))
    if name.startswith("efectos_x"):
        k = float(name.removeprefix("efectos_x"))
        for e in CALENDAR_EFFECTS:
            cfg["effects"][e]["effect_pct"] *= k
    elif name.startswith("agotados_"):
        p = int(name.removeprefix("agotados_")) / 100
        cfg["censoring"]["target_stockout_share"] = [p - 0.01, p + 0.01]
    elif name.startswith("ruido_x"):
        k = float(name.removeprefix("ruido_x"))
        cfg["noise"]["dispersion_by_type"] = {
            t: r / k**2 for t, r in cfg["noise"]["dispersion_by_type"].items()
        }
    else:
        raise ValueError(name)
    return cfg


SCENARIOS = ["efectos_x0.5", "efectos_x1.5", "agotados_5", "agotados_25", "ruido_x1.5"]


def use_data_dir(path) -> None:
    """Apunta los módulos que leen data/synthetic a otra carpeta."""
    for mod in (features, baselines, eff_mod):
        mod.SYNTHETIC = path


def generate(name: str):
    data = OUT / name / "data"
    data.mkdir(parents=True, exist_ok=True)
    out = simulate.run(scenario_config(name))
    for k in ("stores", "demand_true", "sales_observed", "effects_true", "signals"):
        out[k].to_parquet(data / f"{k}.parquet", index=False)
    (data / "generator_manifest.json").write_text(
        json.dumps(out["manifest"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return data, out["manifest"]


def week_type(weeks: pd.Series) -> np.ndarray:
    w = pd.read_parquet(ROOT / "data" / "processed" / "exog_weekly.parquet").set_index("week_start")
    kind = np.select([w["carnaval_week"], w["december_week"]], ["Carnaval", "diciembre"], "")
    t = pd.Series(kind, index=w.index)
    return t.reindex(weeks).to_numpy()


def evaluate(fq: pd.DataFrame, fb: pd.DataFrame, eff: pd.DataFrame, stores: pd.DataFrame) -> dict:
    """Las cifras de H1-H6 de un escenario."""
    alpha = load_config("experiment")["significance"]["alpha"]
    zones = stores.set_index("store_id")["zone_id"]
    res = {}
    for k, g in [*fq.groupby("model"), *fb.groupby("model")]:
        res[f"pinball_{k}"] = summarize(g, "y_obs")["pinball"]
    model, base = fq[fq["model"] == "lgbm_venta_cqr"], fb[fb["model"] == "auto_theta"]
    res["mejora_vs_auto_theta"] = 1 - res["pinball_lgbm_venta_cqr"] / res["pinball_auto_theta"]
    res["mejora_vs_ma4"] = 1 - res["pinball_lgbm_venta_cqr"] / res["pinball_ma4"]
    dm = dm_table(loss_differentials(model, base, zones), (1, 8), alpha)
    res["localidades_dm_holm"] = int(dm["significativo_holm"].sum())
    res["cobertura_lgbm_venta_cqr"] = summarize(model, "y_obs")["coverage_80"]
    peak = fq[week_type(fq["week_start"]) != ""]
    b0 = summarize(peak[peak["model"] == "lgbm_venta_cqr"], "y_true")["bias"]
    b1 = summarize(peak[peak["model"] == "lgbm_demanda_cqr"], "y_true")["bias"]
    res["sesgo_picos_sin_correccion"], res["sesgo_picos_con_correccion"] = b0, b1
    res["reduccion_sesgo_picos"] = 1 - abs(b1) / abs(b0)
    main = eff[eff["variable"].isin(eff_mod.MAIN_EFFECTS)]
    res["efectos_recuperados_de_10"] = int(main["contiene_verdad"].sum())
    res["placebo_contiene_cero"] = bool(
        eff.loc[eff["variable"] == "placebo", "contiene_cero"].item()
    )
    home = eff.set_index("variable")["contiene_cero"]
    res["junior_local_ok"] = bool(
        not home["junior_home:metropolitana"]
        and all(home[f"junior_home:{z}"] for z in ("riomar", "suroccidente", "suroriente"))
    )
    return res


def run_base() -> dict:
    origins = sorted(
        pd.read_parquet(ROOT / "outputs" / "quantile" / "forecasts.parquet")["origin"].unique()
    )
    keep = [origins[i] for i in ORIGIN_IDX]
    fq = pd.read_parquet(ROOT / "outputs" / "quantile" / "forecasts.parquet")
    fb = pd.read_parquet(ROOT / "outputs" / "baselines" / "forecasts.parquet")
    fb = fb[(fb["level"] == "tienda") & fb["model"].isin(["auto_theta", "ma4"])]
    eff = pd.read_csv(ROOT / "outputs" / "validation" / "effects.csv")
    stores = pd.read_parquet(ROOT / "data" / "synthetic" / "stores.parquet")
    man = json.loads((ROOT / "data" / "synthetic" / "generator_manifest.json").read_text("utf-8"))
    res = evaluate(fq[fq["origin"].isin(keep)], fb[fb["origin"].isin(keep)], eff, stores)
    return {"escenario": "base", "agotados": man["stockout_flag_share_observed"],
            "venta_perdida": man["lost_sales_share"], **res}  # fmt: skip


def run_scenario(name: str) -> dict:
    t0 = time.time()
    data, man = generate(name)
    use_data_dir(data)
    try:
        fq, _, _ = quantile.run(origin_idx=ORIGIN_IDX)
        fb = baselines.run({"tienda": ["ma4", "auto_theta"]}, origin_idx=ORIGIN_IDX)
        eff = eff_mod.estimate()
        stores = pd.read_parquet(data / "stores.parquet")
    finally:
        use_data_dir(ROOT / "data" / "synthetic")
    res = evaluate(fq, fb, eff, stores)
    print(f"{name}: {time.time() - t0:.0f} s", flush=True)
    return {"escenario": name, "agotados": man["stockout_flag_share_observed"],
            "venta_perdida": man["lost_sales_share"], **res}  # fmt: skip


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    names = sys.argv[1:] or SCENARIOS
    for name in ["base", *names]:
        path = OUT / f"{name}.json"
        if path.exists():
            continue
        res = run_base() if name == "base" else run_scenario(name)
        path.write_text(
            json.dumps(res, ensure_ascii=False, indent=2, default=float) + "\n", "utf-8"
        )
    rows = [json.loads((OUT / f"{n}.json").read_text("utf-8")) for n in ["base", *SCENARIOS]
            if (OUT / f"{n}.json").exists()]  # fmt: skip
    t = pd.DataFrame(rows)
    t.to_csv(OUT.parent / "sensitivity.csv", index=False, float_format="%.6f", lineterminator="\n")
    print(t.T.to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
