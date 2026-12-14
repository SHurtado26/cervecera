# Registro de decisiones

Cada decisión de diseño con alternativas razonables queda aquí, con fecha y motivo.

## 2026-12-13: Fase 0

| # | Decisión | Alternativa descartada | Motivo |
|---|---|---|---|
| D1 | Repositorio propio `SHurtado26/cervecera`, clonado en `proyectos/11-cervecera/` | Carpeta dentro de HV2 sin repositorio propio | Se publica como proyecto independiente; el nombre no usa marcas |
| D2 | Entorno con `venv` + `pip`, Python 3.13 | `uv` | Ya instalado; menos dependencias de herramientas |
| D3 | `src/` es un paquete (`from src.generator import ...`) | Paquete con nombre propio (`cervecera/`) | Respeta la estructura acordada sin nombres genéricos como `models` en el espacio global |
| D4 | Carpetas añadidas a la estructura acordada: `data/external/` (Favorita, no se sube), `reports/figures/`, `docs/` | No añadirlas | Favorita puede tener licencia que impide redistribuir; figuras y decisiones necesitan lugar fijo |
| D5 | Objetivos de `make` no implementados fallan con mensaje | Que no hagan nada y terminen bien | Un objetivo que «pasa» sin producir nada daría una falsa señal |
| D6 | Zonas = 5 localidades oficiales de Barranquilla | Zonas inventadas | Mejora 3: geografía real |
| D7 | Efectos de festivo (+6 %) y partido (+10 %) añadidos como supuestos iniciales | Dejarlos sin valor | El modelo de demanda acordado los incluye; se calibran o se ajustan en Fase 2 |
| D8 | Tolerancia de cobertura del intervalo 80 %: ±3 pp | ±5 pp | Exigente pero alcanzable con calibración conformal; se fija en el pre-registro |
| D9 | Diebold-Mariano con corrección de Holm | Sin corrección | Muchas comparaciones (zona × horizonte) inflan los falsos positivos |
| D10 | Coherencia jerárquica exigida en media/P50; P10 y P90 de zona salen de sumar trayectorias, no de sumar cuantiles | Sumar cuantiles | Los cuantiles no son aditivos; sumar P90 de tiendas sobreestima el P90 de zona |
| D11 | Partidos: lista manual con fuente por fila; sin fuente citable, solo escenario | Fuente automática | No se conoce fuente abierta confiable |
| D12 | Ubicación de tiendas con OpenStreetMap (ODbL) | Google Places | Los términos de Places no permiten almacenar los datos |

## 2026-12-13: Fase 1

| # | Decisión | Alternativa descartada | Motivo |
|---|---|---|---|
| D13 | Clima observado: Open-Meteo ERA5, 1981-2026 | Estación del IDEAM | API documentada, licencia CC BY 4.0 y 45 años para climatología |
| D14 | Pronóstico real solo para el horizonte de 1 semana (Previous Runs API, desde 2024); para 2 a 8 semanas se usa climatología calculada solo con el pasado | Ruido artificial | No existe pronóstico meteorológico útil a más de unas 2 semanas; antes de 2024 no hay archivo. En la Fase 7, los errores reales de 2024-2026 se remuestrean para los años anteriores |
| D15 | Carnaval por regla litúrgica, con excepciones reales 2021 (virtual) y 2022 (aplazado al 26-29 de marzo) | Solo la regla | La regla habría marcado un Carnaval que no ocurrió |
| D16 | El puente se asigna a la semana de su sábado | Marcar todos sus días | Un puente con festivo en lunes partía en dos semanas y marcaba el 41 % de las semanas |
| D17 | Partidos: Selección Colombia (CC0), con columna aparte para partidos oficiales; Junior excluido | Lista manual del Junior | No hay fuente abierta citable para el Junior |
| D18 | Índice DANE de bebidas alcohólicas y tabaco (nacional) para la forma estacional | Google Trends | Fuente oficial; Trends no tiene API oficial |
| D19 | Datos crudos en git con su `.meta.json` y hash | Solo script de descarga | Son ~7 MB; garantizan reproducibilidad si una fuente cambia |
