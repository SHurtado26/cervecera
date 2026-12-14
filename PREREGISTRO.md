# Pre-registro de hipótesis y umbrales

> Este archivo se guarda en el repositorio **antes** de entrenar cualquier modelo de las
> Fases 4 a 9. Su historia en git es la prueba: el commit que lo crea es anterior a todo
> resultado de modelos. Un cambio posterior solo se admite como **enmienda** al final del
> archivo, con fecha y motivo, y el resultado se reporta con el umbral original y el nuevo.

Fecha: 2026-12-14. Autor: Santiago Hurtado Jiménez.

## Diseño fijo

| Elemento | Valor | Dónde está |
|---|---|---|
| Datos de evaluación | Ventas sintéticas de 300 tiendas, semanas 2019-01-07 a 2025-12-29, semilla 20261213 | `config/generator.yaml`, `config/experiment.yaml` |
| Validación | Origen móvil con ventana creciente, mínimo 156 semanas de entrenamiento, 12 orígenes cada 4 semanas, horizontes 1 a 8. Los 12 orígenes son los **últimos** posibles: cubren 2025 | `config/experiment.yaml`, `src/evaluation/rolling.py` |
| Información disponible en el origen | Solo semanas anteriores al origen. El clima de la semana pronosticada entra como **pronóstico archivado**; el observado solo como cota superior aparte | `config/features.yaml` |
| Niveles | Tienda (300 series), localidad (5) y ciudad (1) | — |
| Métrica principal | Pérdida pinball promedio de P10, P50 y P90 contra la **venta observada**, a nivel tienda, horizontes 1 a 4 | `src/evaluation/metrics.py` |
| Métricas secundarias | WAPE del P50, cobertura y ancho del intervalo P10-P90, sesgo del P50 frente a la **demanda verdadera** (solo posible por ser sintético) | — |
| Modelo base de referencia | El mejor de los modelos base de la Fase 4 según la métrica principal | `outputs/baselines/` |
| Prueba de significancia | Diebold-Mariano por localidad y horizonte, corrección de Holm, α = 0,05 | `config/experiment.yaml` |

## Hipótesis y umbrales de éxito

| # | Hipótesis | Se cumple si | Fase |
|---|---|---|---|
| H1 | El modelo por cuantiles con variables de calendario y clima mejora al mejor modelo base | Pinball a nivel tienda, horizontes 1-4, al menos **10 % menor** y Diebold-Mariano significativo (Holm) en al menos 3 de las 5 localidades | 5 y 7 |
| H2 | Tras la calibración conformal el intervalo P10-P90 cumple la cobertura prometida | Cobertura entre **77 % y 83 %** a nivel tienda en cada horizonte del 1 al 8 | 5 y 7 |
| H3 | La corrección por agotados reduce el sesgo en las semanas pico | El sesgo del P50 frente a la demanda verdadera en semanas de Carnaval y diciembre baja al menos **50 %** frente al mismo modelo sin corrección | 5 |
| H4 | El modelo recupera los efectos verdaderos | El intervalo del 90 % de cada efecto contiene el valor verdadero en al menos **7 de 10** efectos principales (calor, lluvia, Carnaval, pre-Carnaval, festivo, quincena, Selección, partido del Junior, final del Junior, diciembre) | 7 |
| H5 | El placebo no tiene efecto | Su intervalo del 90 % contiene el cero | 7 |
| H6 | El efecto del Junior de local se encuentra solo donde existe | Estimado en la localidad Metropolitana con intervalo que excluye el cero; en Riomar, Suroccidente y Suroriente el intervalo contiene el cero | 7 |
| H7 | Usar el pronóstico del clima en vez del observado cuesta poco | El WAPE del P50 empeora **menos de 2 puntos** con el pronóstico archivado (semanas de 2024-2025 con pronóstico disponible) | 7 |
| H8 | La regla de despacho por cuantiles ahorra frente a la práctica actual | Con el mismo nivel de servicio, costo total al menos **10 % menor** que la política de media móvil de 4 semanas por factor | 8 |
| H9 | El método funciona con datos reales | En Favorita (licores, vino y cerveza), el modelo mejora al estacional ingenuo en pinball con Diebold-Mariano significativo | 7b |

## Reglas para reportar

1. Toda hipótesis se reporta, se cumpla o no. No se reemplaza un umbral después de ver resultados.
2. Si una hipótesis no se puede evaluar (por ejemplo, falta de datos de Favorita), se dice y se explica por qué.
3. Los resultados se generan con código del repositorio y quedan en `outputs/experiments.csv`.

## Enmiendas

Ninguna.
