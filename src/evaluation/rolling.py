"""Validación con origen móvil (ventana creciente), igual que en ALEE.

Un origen es la primera semana que se pronostica: el modelo solo ve las semanas anteriores.
El horizonte h es la semana origen + h - 1. Los 12 orígenes son los últimos posibles, cada
4 semanas, de modo que el último horizonte del último origen es la última semana con datos.
"""

from __future__ import annotations

import pandas as pd


def rolling_origins(weeks: pd.Series | pd.DatetimeIndex, cfg: dict) -> list[pd.Timestamp]:
    """Orígenes de evaluación según config/experiment.yaml."""
    w = pd.DatetimeIndex(sorted(pd.unique(pd.DatetimeIndex(weeks))))
    ro, max_h = cfg["rolling_origin"], max(cfg["horizons"])
    last = len(w) - max_h  # índice del último origen posible
    idx = [last - ro["step_weeks"] * k for k in range(ro["n_folds"])][::-1]
    if idx[0] < ro["min_train_weeks"]:
        raise ValueError(
            f"el primer origen tendría {idx[0]} semanas de entrenamiento; "
            f"el mínimo es {ro['min_train_weeks']}"
        )
    return [w[i] for i in idx]


def split(df: pd.DataFrame, origin: pd.Timestamp, max_h: int, week_col: str = "week_start"):
    """(entrenamiento, prueba): entrenamiento < origen; prueba = origen + 0..max_h-1 semanas."""
    origin = pd.Timestamp(origin)
    end = origin + pd.to_timedelta(7 * max_h, unit="D")
    return df[df[week_col] < origin], df[(df[week_col] >= origin) & (df[week_col] < end)]
