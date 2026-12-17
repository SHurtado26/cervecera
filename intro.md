# De la demanda a la ruta: pronóstico de cerveza en Barranquilla

```{image} _static/portada.png
:alt: Mapa de 300 tiendas sobre la población de Barranquilla y serie de demanda y venta semanal
:width: 100%
:align: center
```

## Santiago Hurtado Jiménez

Estudiante de Ciencia de Datos, Universidad del Norte · [github.com/SHurtado26](https://github.com/SHurtado26)

:::{admonition} Introducción
:class: tip

- Una cervecera que vende por **tiendas de barrio** tiene que decidir cada semana **cuántas cajas despachar a cada tienda**. Si se queda corta, la tienda se agota y la venta se pierde. Si se pasa, el producto se queda quieto y el camión hizo viajes de más.
- En Barranquilla la demanda la mueven el **calor**, la **lluvia**, la **quincena**, los **festivos**, los **partidos de la Selección y del Junior**, **diciembre** y, sobre todo, el **Carnaval**, que cambia de fecha cada año.
- Este proyecto responde: **¿cuántas cajas necesita cada tienda y cada zona cada semana, con qué rango de incertidumbre, y cuánto inventario de seguridad conviene llevar?**
- No entrega un solo número sino un **rango (P10, P50 y P90)** y una **cantidad a despachar** por tienda. Esa cantidad es la entrada de un segundo proyecto que **optimiza las rutas** de reparto: por eso el nombre, «de la demanda a la ruta».
- Herramientas: `Python`, `pandas`, `scikit-learn`, `LightGBM`, `statsforecast`, regresión cuantílica conformal, simulación Monte Carlo y un servidor MCP.
- Es un **proyecto personal e independiente**. No está afiliado a ninguna cervecera ni usa sus datos.
:::

:::{admonition} Honestidad de datos: tres capas
:class: warning

No hay datos reales de ventas de ninguna empresa. El proyecto se construye en tres capas:

| Capa | Qué es | Origen |
|---|---|---|
| A | Clima, pronóstico del tiempo archivado, calendario, Carnaval, partidos, población por localidad, índice de ventas del DANE | **Público y real**, con fuente, licencia y fecha de descarga |
| B | Ventas por tienda y semana | **Sintético**: un generador con efectos verdaderos conocidos, movido por los datos reales de la capa A |
| C | Validación | Se mide si los modelos **recuperan los efectos verdaderos** y si sus rangos cumplen la cobertura prometida |

Como en el mundo sintético se conoce la verdad, se puede comprobar algo que con datos reales es imposible: si el modelo encontró los efectos correctos. Para mostrar que el método también funciona fuera del mundo sintético, se aplicará a un dataset **real** de ventas de licores, vino y cerveza (Corporación Favorita, Ecuador).

Cada tabla y gráfico indica si su dato es sintético o real.
:::

:::{admonition} Hallazgos hasta ahora
:class: important

- **Las fechas pesan más que el clima.** En los datos de la red, diciembre vende +42 % frente a octubre-noviembre y una semana de Carnaval +30 % frente a una semana normal. El calor suma cerca de 1,3 % por grado y una semana lluviosa resta 3,4 %.
- **El Junior se nota donde juega.** Cuando es local en el Metropolitano, la localidad Metropolitana pasa de 15,9 % a 16,9 % de la venta de la ciudad. Pero como juega casi tres de cada cuatro semanas, una lectura simple no ve el efecto de que juegue: se confunde con el nivel normal de venta.
- **Los agotados esconden demanda justo en los picos.** El 12,7 % de las semanas una tienda vende todo lo que tenía; en Carnaval, el 23,7 %. La venta registrada deja por fuera el 4,5 % de la demanda de la red y el 9,1 % en Carnaval.
- **Mirar solo la venta engaña.** Una lectura descriptiva acierta qué eventos importan, pero subestima diciembre en 17 puntos y el partido del Junior en 7, y sobreestima los eventos que coinciden con otros en 2 a 7 puntos. Corregir eso es el trabajo de los modelos.
- **Los modelos simples ya dan una vara concreta.** En 2025, a 1-8 semanas, el mejor modelo base (AutoTheta) se equivoca en 3,76 cajas de pérdida pinball por tienda y semana, 7,6 % menos que la práctica actual de pedir la media de 4 semanas. El modelo de la Fase 5 debe bajar de 3,39 para cumplir la hipótesis pre-registrada (con la métrica original, a 1-4 semanas, de 3,22).
- **Diciembre es donde todos fallan.** Frente a la demanda verdadera de diciembre, AutoTheta se queda 23 % corto y AutoETS 43 %: aprenden de ventas recortadas por agotados y repiten el recorte.
- **El pronóstico por cuantiles supera la vara (preliminar).** LightGBM con calibración conformal se equivoca en 3,26 cajas de pinball por tienda a 1-8 semanas: 13 % menos que el mejor modelo base y 20 % menos que la práctica actual. Su rango P10-P90 acierta entre 79 % y 81 % de las veces en cada horizonte, como se prometió. Falta la prueba de Diebold-Mariano (Fase 7).
- **Corregir los agotados recupera la demanda escondida.** Una binomial negativa censurada recupera el 98 % de la demanda de las semanas agotadas (la venta registrada solo muestra el 80 %) y con ella el sesgo en Carnaval y diciembre baja 53 %. En Carnaval solo, baja 38 %.
- **Despachar con el pronóstico cuesta un cuarto menos que la práctica actual (H8).** Atendiendo la misma demanda (95 %), la regla por cuantiles cuesta 25,5 % menos (intervalo del 90 %: 22-29 %) y deja un tercio menos de cajas sobrantes. El ahorro se sostiene con cualquier proporción de costos entre 2:1 y 9:1.
- **De las hipótesis pre-registradas se cumplen H1, H2, H3, H4, H6 y H7; H5 (placebo) no.** El modelo le gana a AutoTheta 13-14 % con Diebold-Mariano significativo en las 5 localidades, y sigue ganando en los 5 escenarios de sensibilidad. La corrección de agotados, en cambio, solo reduce el sesgo a la mitad cuando los agotados son frecuentes.
- **Sumar desde las tiendas pronostica mejor la ciudad, pero su rango se confía de más.** Con 208 escenarios conjuntos de las 300 tiendas, tienda, localidad y ciudad cuadran por construcción, y el error de la ciudad es 54 % menor que pronosticarla directamente con AutoETS. Pero su rango P10-P90 acierta el 73 % de las semanas, no el 80 %.
- **Una tienda varía 38 % de una semana a otra** aun sin eventos: un solo número no basta para despachar, hace falta un rango y una regla de decisión.

Todas estas cifras salen de los **datos sintéticos** (capa B) y se calculan en los capítulos 2 a 8.
:::

## Contenido

| Capítulo | Estado |
|---|---|
| [Metodología](metodologia.md) | En curso |
| [1. Datos públicos de Barranquilla](notebooks/01_datos_publicos.ipynb) | Completado |
| [2. Generador con verdad conocida](notebooks/02_generador.ipynb) | Completado |
| [3. Análisis exploratorio](notebooks/03_eda.ipynb) | Completado |
| [4. Modelos base](notebooks/04_modelos_base.ipynb) | Completado |
| [5. Pronóstico por cuantiles y corrección de agotados](notebooks/05_cuantiles.ipynb) | Completado |
| [6. Tiendas, localidades y ciudad: pronósticos que suman](notebooks/06_jerarquia.ipynb) | Completado |
| [7. Validación: ¿se cumplió lo prometido?](notebooks/07_validacion.ipynb) | Completado (sin Favorita) |
| [8. Cuántas cajas despachar](notebooks/08_despacho.ipynb) | Completado |
| 9. Escenarios | Pendiente |
| 10. Contrato de datos para el proyecto de rutas | Pendiente |

**Código y datos:** [github.com/SHurtado26/cervecera](https://github.com/SHurtado26/cervecera). Las decisiones de diseño, con su motivo, están en [docs/decisiones.md](https://github.com/SHurtado26/cervecera/blob/main/docs/decisiones.md).
