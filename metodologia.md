# Metodología

## Pregunta problema

¿Cuántas cajas de cerveza necesita cada tienda y cada zona de Barranquilla cada semana, con qué rango de incertidumbre, y cuánto inventario de seguridad conviene llevar según el nivel de servicio que se quiera garantizar?

## Datos públicos (capa A)

| Fuente | Qué aporta | Licencia |
|---|---|---|
| [Open-Meteo, archivo ERA5](https://open-meteo.com/en/docs/historical-weather-api) | Temperatura máxima y lluvia diarias de Barranquilla desde 1981 | CC BY 4.0 |
| [Open-Meteo, Previous Runs](https://open-meteo.com/en/docs/previous-runs-api) | El pronóstico del tiempo que **se conocía** 1 a 7 días antes, desde 2024 | CC BY 4.0 |
| [DANE, Encuesta Mensual de Comercio](https://www.dane.gov.co/index.php/estadisticas-por-tema/comercio-interno/encuesta-mensual-de-comercio-emc) | Índice real de ventas de bebidas alcohólicas y tabaco, 2013-2026: forma de la temporada | Uso libre con cita |
| Librería `holidays` y reglas de calendario | Festivos de Colombia (Ley Emiliani), puentes, quincenas, fechas del Carnaval | MIT |
| [martj42, resultados internacionales](https://github.com/martj42/international_results) | Partidos oficiales de la Selección Colombia | CC0 |
| ESPN, calendario del Atlético Junior | Partidos del Junior 2019-2026 (liga, Copa Colombia, Libertadores, Sudamericana): fecha, rival, local o visitante, fase y estadio | Sin licencia declarada: se guardan solo hechos de calendario |
| [OpenStreetMap](https://www.openstreetmap.org) | Límites de las 5 localidades de Barranquilla | ODbL |
| [GHSL GHS-POP R2023A](https://human-settlement.emergency.copernicus.eu/) | Población en celdas de unos 90 m: dónde vive la gente | CC BY 4.0 |

Cada archivo descargado guarda su URL, licencia, fecha y huella (`sha256`), y una prueba automática verifica que no haya cambiado. Detalle en el [diccionario de datos](https://github.com/SHurtado26/cervecera/blob/main/docs/diccionario_datos.md).

## Generador sintético (capa B)

- **300 tiendas** repartidas entre las 5 localidades según su población (GHSL) y ubicadas en celdas pobladas reales: 60 % tiendas de barrio, 25 % minimercados, 15 % estaderos.
- **365 semanas** (enero de 2019 a diciembre de 2025). La demanda sigue una binomial negativa cuyo nivel depende del clima, el calendario, la tendencia y una temporada **calibrada con el índice del DANE**.
- **Efectos verdaderos conocidos**, guardados en una tabla: por ejemplo, Carnaval +30 % (+45 % en estaderos), diciembre +60 %, quincena +5 %, lluvia −4 %, partido del Junior +6 % (+12 % en estaderos), final del Junior +15 % adicional y partido de local +8 % solo en la localidad del estadio.
- **Agotados**: cada tienda pide según lo que vendió las 4 semanas anteriores. Cuando la demanda supera el inventario, solo se registra lo que había (venta censurada). El factor de seguridad se ajustó para que el 11,5 % de las semanas queden censuradas.
- **Trampas para los modelos**: un efecto del calor que no es lineal, un Carnaval lluvioso que vende menos y una variable **placebo** sin ningún efecto. Un modelo que encuentre efecto en el placebo está sobreajustando.

## Validación (capa C)

- **Origen móvil**: el modelo se entrena con el pasado y se prueba en las semanas siguientes, avanzando de 4 en 4 semanas. Nunca se usan datos futuros, ni siquiera el clima observado: se compara con el **pronóstico del tiempo que se conocía** en ese momento.
- **Siempre contra un modelo base**: estacional ingenuo, media móvil, ETS y AutoARIMA. Las diferencias se prueban con Diebold-Mariano y corrección de Holm.
- **Métricas**: error del P50 (WAPE), calidad del rango completo (pérdida pinball, CRPS) y **cobertura**: un rango P10-P90 debe contener la demanda real cerca del 80 % de las veces (±3 puntos).
- **Pre-registro**: las hipótesis y los umbrales de éxito se guardan en el repositorio **antes** de entrenar.

## Fases

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Repositorio, entorno, pruebas automáticas, configuración | Terminada |
| 1 | Datos públicos: clima, pronóstico archivado, calendario, DANE, población | Terminada |
| 2 | Generador con verdad conocida, agotados, trampas y calibración | Terminada |
| 3 | Análisis exploratorio | Terminada |
| 4 | Modelos base y pre-registro | Terminada |
| 5 | Pronóstico por cuantiles, calibración conformal, corrección de agotados | Terminada |
| 6 | Coherencia tienda → zona → ciudad | Terminada |
| 7 | Validación con origen móvil, recuperación de efectos, sensibilidad; réplica sobre Favorita (datos reales) | En revisión (Favorita pendiente) |
| 8 | Regla de despacho (newsvendor) y comparación de políticas | Pendiente |
| 9 | Escenarios Monte Carlo | Pendiente |
| 10 | Contrato de datos para el proyecto de rutas | Pendiente |
| 11-13 | Tablero, servidor MCP, informe técnico | Pendiente |

:::{admonition} Limitaciones
:class: warning
- Las ventas son sintéticas: los resultados muestran que el **método** funciona cuando se conoce la verdad, no cuánto vende una empresa real.
- Los efectos del generador son supuestos razonables, no estimaciones de mercado; solo la forma de la temporada está calibrada con el DANE.
- El mundo sintético no tiene pandemia (decisión D25).
:::
