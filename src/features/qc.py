"""Gráficos de control de calidad de la Capa A. Uso: python -m src.features.qc

Cada figura indica en el título o pie el origen del dato. Se guardan en reports/figures/.
"""

from __future__ import annotations

import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from src.config import ROOT  # noqa: E402

PROCESSED = ROOT / "data" / "processed"
FIG = ROOT / "reports" / "figures"
SRC_WEATHER = "Fuente: Open-Meteo (ERA5), CC BY 4.0. Dato público real."
SRC_FC = "Fuente: Open-Meteo Previous Model Runs API, CC BY 4.0. Dato público real."
SRC_DANE = "Fuente: DANE, Encuesta Mensual de Comercio, índices empalmados. Dato público real."
SRC_CAL = "Fuente: librería holidays, regla litúrgica + excepciones con fuente, martj42 (CC0)."


def _save(fig, name: str, source: str) -> None:
    fig.text(0.01, 0.01, source, fontsize=8, color="#555")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(FIG / name, dpi=130)
    plt.close(fig)


def seasonal_factors_dane(dane: pd.DataFrame) -> pd.DataFrame:
    """Factor estacional mensual: índice / media móvil centrada de 12 meses.

    Excluye 2020-2021 (pandemia). Es descriptivo; la calibración formal es de la Fase 2.
    """
    d = dane.set_index("month")["index_real"]
    trend = d.rolling(12, center=True).mean().rolling(2).mean().shift(-1)
    ratio = (d / trend).dropna()
    ratio = ratio[~ratio.index.year.isin([2020, 2021])]
    out = ratio.groupby(ratio.index.month).agg(["mean", "std", "count"])
    out.index.name = "month_of_year"
    return out.reset_index()


def main() -> int:
    FIG.mkdir(parents=True, exist_ok=True)
    w = pd.read_parquet(PROCESSED / "exog_weekly.parquet")
    fc = pd.read_parquet(PROCESSED / "weather_forecast_weekly.parquet")
    dane = pd.read_parquet(PROCESSED / "dane_emc_alcohol_monthly.parquet")
    recent = w[w["week_start"] >= "2019-01-01"]

    # 1. Clima semanal 2019-2026
    fig, ax = plt.subplots(2, 1, figsize=(11, 6), sharex=True)
    ax[0].plot(recent["week_start"], recent["tmax_mean_c"], lw=0.9)
    ax[0].set_ylabel("°C")
    ax[0].set_title("Barranquilla: temperatura máxima media semanal")
    ax[1].bar(recent["week_start"], recent["precip_mm_week"], width=6)
    ax[1].set_ylabel("mm")
    ax[1].set_title("Lluvia total semanal")
    _save(fig, "qc_01_clima_semanal.png", SRC_WEATHER)

    # 2. Climatología por semana del año (1981-2025)
    clim = w[w["year"] <= 2025].groupby("iso_week")[["tmax_mean_c", "precip_mm_week"]]
    q = clim.quantile([0.1, 0.5, 0.9]).unstack()
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    for a, var, unit in [(ax[0], "tmax_mean_c", "°C"), (ax[1], "precip_mm_week", "mm")]:
        a.fill_between(q.index, q[(var, 0.1)], q[(var, 0.9)], alpha=0.3, label="P10-P90")
        a.plot(q.index, q[(var, 0.5)], label="mediana")
        a.set_xlabel("semana del año")
        a.set_ylabel(unit)
        a.legend()
    ax[0].set_title("Climatología 1981-2025: temperatura máxima")
    ax[1].set_title("Climatología 1981-2025: lluvia semanal")
    _save(fig, "qc_02_climatologia.png", SRC_WEATHER)

    # 3. Pronóstico archivado frente a observado
    m = fc.merge(w, on="week_start")
    fig, ax = plt.subplots(1, 2, figsize=(10, 4.5))
    ax[0].scatter(m["tmax_mean_c"], m["tmax_mean_fc_c"], s=12)
    lim = [
        m[["tmax_mean_c", "tmax_mean_fc_c"]].min().min(),
        m[["tmax_mean_c", "tmax_mean_fc_c"]].max().max(),
    ]
    ax[0].plot(lim, lim, "k--", lw=0.8)
    ax[0].set_xlabel("observado ERA5 (°C)")
    ax[0].set_ylabel("pronosticado (°C)")
    ax[0].set_title(f"Tmax semanal, n={len(m)} semanas")
    ax[1].scatter(m["precip_mm_week"], m["precip_mm_week_fc"], s=12)
    lim = [0, m[["precip_mm_week", "precip_mm_week_fc"]].max().max()]
    ax[1].plot(lim, lim, "k--", lw=0.8)
    ax[1].set_xlabel("observado ERA5 (mm)")
    ax[1].set_ylabel("pronosticado (mm)")
    ax[1].set_title("Lluvia semanal")
    _save(fig, "qc_03_pronostico_vs_observado.png", SRC_FC + " Observado: ERA5.")

    # 4. Índice DANE y factores estacionales
    sf = seasonal_factors_dane(dane)
    sf.to_csv(PROCESSED / "dane_alcohol_seasonal_factors.csv", index=False)
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    ax[0].plot(dane["month"], dane["index_real"])
    ax[0].axvspan(pd.Timestamp("2020-03-01"), pd.Timestamp("2021-12-31"), color="grey", alpha=0.2)
    ax[0].set_title("Ventas reales: bebidas alcohólicas y tabaco (2019=100)")
    ax[1].bar(sf["month_of_year"], sf["mean"], yerr=sf["std"])
    ax[1].axhline(1, color="k", lw=0.8)
    ax[1].set_xticks(range(1, 13))
    ax[1].set_title("Factor estacional mensual (sin 2020-2021)")
    _save(fig, "qc_04_dane_bebidas_alcoholicas.png", SRC_DANE + " Total nacional, incluye tabaco.")

    # 5. Eventos de calendario por año
    ev = recent.groupby("year")[
        ["holiday_week", "bridge_week", "carnaval_week", "quincena_week", "official_match_week"]
    ].sum()
    fig, ax = plt.subplots(figsize=(10, 4))
    ev.plot(kind="bar", ax=ax)
    ax.set_ylabel("semanas con el evento")
    ax.set_title("Semanas con eventos de calendario por año")
    _save(fig, "qc_05_calendario.png", SRC_CAL)

    # 6. Población por localidad (GHSL) dentro de los polígonos de OSM
    grid_path = PROCESSED / "population_grid.parquet"
    if grid_path.exists():
        g = pd.read_parquet(grid_path)
        fig, ax = plt.subplots(figsize=(7, 7))
        for zone, gz in g.groupby("zone_id"):
            ax.scatter(gz["lon"], gz["lat"], s=gz["pop"] / 40, alpha=0.5, label=zone)
        ax.set_aspect("equal")
        ax.legend(markerscale=3, fontsize=8)
        ax.set_title("Población 2020 por celda de ~90 m, por localidad")
        _save(
            fig,
            "qc_06_poblacion_localidades.png",
            "Fuente: JRC GHS-POP R2023A (CC BY 4.0); localidades: OpenStreetMap (ODbL).",
        )

    print(f"figuras en {FIG.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
