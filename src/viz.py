"""Gráficos (Plotly) y tablas (itables) interactivos para los notebooks y el libro.

Todos los gráficos se pueden ampliar y muestran el valor al pasar el cursor; todas las
tablas se pueden ordenar por columna y, si son largas, buscar y paginar. Cada gráfico y
cada tabla lleva su origen (real o sintético).
"""

from __future__ import annotations

import pandas as pd
import plotly.io as pio
from itables import init_notebook_mode
from itables import show as _show

pio.renderers.default = "notebook_connected"
init_notebook_mode(all_interactive=False, connected=True)

TEXTO = "#1f2937"
AMBAR = ["#7a3e0c", "#b8620f", "#e0911a", "#f2b84b", "#f7d98b"]
AZUL, ROJO, GRIS = "#3b6ea8", "#c0392b", "#9ca3af"
TIPO_COLOR = {"barrio": "#e0911a", "minimercado": "#3b6ea8", "estadero": "#7a3e0c"}
ZONA_NOMBRE = {
    "norte_centro_historico": "Norte-Centro Histórico",
    "suroccidente": "Suroccidente",
    "suroriente": "Suroriente",
    "metropolitana": "Metropolitana",
    "riomar": "Riomar",
}
ZONA_COLOR = {
    "Norte-Centro Histórico": "#e0911a",
    "Suroccidente": "#3b6ea8",
    "Suroriente": "#7a3e0c",
    "Metropolitana": "#2f855a",
    "Riomar": "#9b2c2c",
}

REAL = "Dato público real"
SINTETICO = "SINTÉTICO"


def estilo(fig, titulo: str, origen: str, alto: int = 420):
    """Tarjeta blanca con texto oscuro (se lee igual en modo claro y oscuro) y origen del dato."""
    fig.update_layout(
        title=dict(
            text=f"{titulo}<br><sup style='color:#6b7280'>{origen}</sup>",
            font=dict(size=16, color=TEXTO),
        ),
        height=alto,
        template="plotly_white",
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(color=TEXTO, size=13),
        margin=dict(l=20, r=20, t=80, b=30),
        hoverlabel=dict(font_size=13),
        legend=dict(bgcolor="rgba(255,255,255,0.7)"),
    )
    grid = dict(gridcolor="rgba(128,128,128,0.2)", zerolinecolor="rgba(128,128,128,0.3)")
    fig.update_xaxes(**grid)
    fig.update_yaxes(**grid)
    return fig


def mostrar(fig, titulo: str, origen: str, alto: int = 420) -> None:
    estilo(fig, titulo, origen, alto).show()


def tabla(
    df: pd.DataFrame | pd.Series,
    origen: str,
    pct: tuple[str, ...] | list[str] = (),
    decimales: int = 2,
    indice: bool = True,
) -> None:
    """Tabla ordenable. Las columnas en `pct` se muestran en puntos porcentuales (×100)."""
    d = df.to_frame() if isinstance(df, pd.Series) else df.copy()
    for c in pct:
        d[c] = (d[c] * 100).round(1)
    d = d.rename(columns={c: f"{c} (%)" for c in pct})
    num = d.select_dtypes("float").columns.difference([f"{c} (%)" for c in pct])
    d[num] = d[num].round(decimales)
    if decimales == 0:
        d[num] = d[num].astype("Int64")
    if indice:
        d = d.reset_index()
    largo = len(d) > 15
    _show(
        d,
        caption=f"Origen: {origen}",
        paging=largo,
        **(
            {}
            if largo
            else {
                "layout": {"topStart": None, "topEnd": None, "bottomStart": None, "bottomEnd": None}
            }
        ),
        showIndex=False,
        classes="display compact cell-border",
        style="width:auto;margin:0 0 1em 0;background:white;color:#1f2937",
    )
