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
| D20 | Umbral de calor 32 °C (aprobado por Santiago) | 28 °C | Con 28 °C el efecto nunca se apagaba: la máxima semanal mínima en 45 años fue 28,2 °C. Con 32 °C el efecto está activo en el 63 % de las semanas desde 2019 |
| D21 | «Semana lluviosa» = 60 mm o más (aprobado) | 20 mm | Con 20 mm, el 55 % de las semanas eran «lluviosas». Con 60 mm (percentil 75), el 24,5 % |
| D22 | Efecto explícito de temporada decembrina, semana con 4 o más días de diciembre; valor inicial +60 % a calibrar en Fase 2 (aprobado) | Solo términos de Fourier | El DANE muestra diciembre en 2,35 veces la media; dos términos de Fourier no capturan un pico de un mes. El índice incluye tabaco y cadenas, así que el valor para tiendas de barrio se fija por debajo y queda como supuesto |
| D23 | Solo partidos oficiales de la Selección (aprobado) | Incluir amistosos | 11,6 % de semanas en vez de 20 % |
| D24 | Población: GHS-POP R2023A 2020 (JRC, CC BY 4.0) sumada dentro de los polígonos OSM de las localidades; tiendas ubicadas en celdas pobladas, con probabilidad proporcional a su población (aprobado) | Conteo de edificaciones OSM; solo tiendas reales de OSM | No hay cifra citable de población por localidad; OSM tiene pocas tiendas mapeadas y sesgadas hacia supermercados. Validación: GHSL suma 1.165.955 personas en 2020, 3,3 % menos que el censo DANE 2018 ajustado (1.206.319, ASIS Barranquilla 2023) |

## 2026-12-13: Fase 2

| # | Decisión | Alternativa descartada | Motivo |
|---|---|---|---|
| D25 | El mundo sintético no tiene pandemia; la calibración DANE excluye 2020-2021; el Carnaval virtual de 2021 sí se respeta | Simular confinamientos | Simularlos exigiría fechas y magnitudes con fuente y desviaría el proyecto de su pregunta. Queda como limitación |
| D26 | Forma estacional de enero a noviembre: 2 pares de Fourier ajustados al log del factor mensual DANE (R² = 0,77); diciembre y tendencia quedan como supuestos | Calibrar los 12 meses y la tendencia | El DANE incluye tabaco y cadenas: implicaría diciembre +143 % y crecimiento real de 3,1 %/año. Se usan +60 % y 2 %, y ambos valores del DANE se reportan |
| D27 | Trampas para el modelo: calor cuadrático (+0,4 % por °C²), Carnaval lluvioso −10 % y placebo con efecto 0 | Generador idéntico a la forma del modelo | Evita la circularidad: recuperar efectos de un generador con la misma forma sería trivial |
| D28 | Factor de seguridad del inventario ajustado por bisección hasta 11,5 % de semanas censuradas (centro del rango 8-15 %): resultó 1,68 | Fijar 1,10 a mano | Con 1,10 y media móvil de ventas censuradas, el agotado se dispara; el rango objetivo era el requisito, no el factor |
| D29 | Bandera de agotado observable = venta igual al inventario (12,7 % de semanas); censura verdadera = demanda mayor al inventario (11,5 %) | Una sola bandera | Una empresa real solo ve la primera; la diferencia son semanas donde la demanda igualó justo el inventario |
| D30 | Ventanas de recepción y minutos de servicio por tipo de tienda en config (supuestos para el Proyecto 2) | Dejarlo para la Fase 10 | `stores.parquet` del contrato los necesita y dependen del tipo |

## 2026-12-13: Fase 3 y libro

| # | Decisión | Alternativa descartada | Motivo |
|---|---|---|---|
| D31 | Sitio público como Jupyter Book (`jupyter-book<2`) publicado por GitHub Actions, con los notebooks ya ejecutados (`execute_notebooks: off`) | Sitio Jekyll que muestra el README; HTML de los notebooks guardado en el repositorio | Mismo formato que los otros proyectos del portafolio; el CI no necesita los datos sintéticos, que no se suben |
| D32 | En el EDA, el efecto descriptivo de una semana se mide como venta ÷ **mediana** de las 13 semanas centradas | Media de 13 semanas | La media se infla con los picos de Carnaval y diciembre que caen en la ventana y deja las semanas tranquilas en 0,92 en vez de 1 |
| D33 | El EDA compara la lectura descriptiva con los efectos verdaderos del generador | Mostrar solo lo descriptivo | Deja una vara explícita para la Fase 5: diciembre −14 pp, Carnaval −4 pp, eventos pequeños +3 a +4 pp |
| D34 | Todo gráfico es Plotly y toda tabla es `itables` (ordenable; con búsqueda y páginas si pasa de 15 filas), con funciones comunes en `src/viz.py`; cada uno indica su origen | Figuras de matplotlib y tablas estáticas | Pedido del autor: el libro debe ser explorable. Las cifras en las tablas se mantienen numéricas (porcentajes ×100) para que ordenen bien |
