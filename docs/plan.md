# Plan de trabajo

Cada fase termina con un resumen de lo hecho, las cifras obtenidas y las decisiones
pendientes. No se avanza sin confirmación.

Mejoras de credibilidad aprobadas el 2026-12-13 (numeración de la propuesta original):
1 Favorita real, 2 calibración con DANE, 3 geografía real, 4 clima pronosticado real,
5 pre-registro, 6 mala especificación y placebo, 7 sensibilidad, 8 modelos base fuertes,
9 probabilidades de escenario desde datos, 11 informe técnico y DOI,
12 prueba de contrato del lado consumidor. Pendiente sin fecha: 10 entrevistas a tenderos.

| Fase | Contenido | Mejoras | Horas est. | Estado |
|---|---|---|---|---|
| 0 | Repositorio, entorno, Makefile, pre-commit, CI, configuración | | 2–3 | terminada |
| 1 | Clima (observado y pronóstico archivado), calendario, Carnaval, partidos, población por localidad, tiendas OSM, índice DANE | 2, 3, 4 | 8–10 | terminada |
| 2 | Generador con verdad conocida, censura, mala especificación, placebo, calibración | 2, 6 | 8–10 | terminada |
| 3 | EDA narrativo | | 3–4 | terminada |
| 4 | Modelos base: semana anterior, media de 4 semanas, estacional ingenuo, media estacional, AutoETS, AutoTheta (AutoARIMA descartado, D38) | 8 | 4–6 | terminada |
| 4b | Pre-registro de hipótesis y umbrales (commit antes de entrenar) | 5 | 1–2 | terminada |
| 5 | GBM por cuantiles, conformal, NB estructural, corrección de censura | | 8–10 | terminada |
| 6 | Jerarquía y reconciliación por trayectorias muestrales (cópula empírica + choque común) | | 4–5 | terminada |
| 7 | Origen móvil, Diebold-Mariano con Holm, recuperación de efectos, sensibilidad | 6, 7 | 8–10 | terminada (sin 7b) |
| 7b | Mismo pipeline sobre Favorita (licores, vino y cerveza) | 1 | 6–8 | pendiente |
| 8 | Newsvendor y comparación de políticas a igual fill rate | | 3–4 | en revisión |
| 9 | Escenarios Monte Carlo con probabilidades derivadas del clima histórico | 9 | 4–5 | pendiente |
| 10 | Contrato, INTERFACE.md, test_contract y lector consumidor en CI | 12 | 4–5 | pendiente |
| 11 | Dashboard HTML/SVG | | 5–6 | pendiente |
| 12 | Servidor MCP de solo lectura (4–5 herramientas) y 10 preguntas verificadas | | 5 | pendiente |
| 13 | README, MODEL_CARD, informe técnico, DOI en Zenodo, viñetas de hoja de vida, resumen para el Proyecto 2 | 11 | 6–8 | pendiente |
