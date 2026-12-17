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

## 2026-12-13: Partidos del Junior

| # | Decisión | Alternativa descartada | Motivo |
|---|---|---|---|
| D35 | Partidos del Atlético Junior 2019-2026 desde el calendario público de ESPN (liga, Copa Colombia, Libertadores, Sudamericana), guardando solo hechos: fecha local, rival, local o visitante, fase y estadio. Las finales de liga 2019-I, 2019-II y 2023-II se verifican en una prueba | Wikipedia por temporada (formato inestable); solo finales armadas a mano | No hay dataset abierto de la liga colombiana; ESPN tiene el calendario completo con estadio y fase. No se sube el JSON original |
| D36 | Tres efectos sintéticos: partido del Junior +6 % (×2 en estaderos), semana de final +15 % adicional (×1,5 en estaderos) y partido de local +8 % solo en las tiendas de la localidad del estadio | Un solo efecto de partido para toda la ciudad | El estadio ubica el efecto en el mapa: Metropolitano en la localidad Metropolitana y Romelio Martínez en Norte-Centro Histórico (centros de OSM dentro de los polígonos). Es una prueba de que el modelo encuentra un efecto que solo existe en una zona |
| D37 | En el EDA, el partido del Junior se mide como semana normal con partido frente a semana normal sin partido; la final se mide fuera de diciembre | Mismo índice que los demás eventos | El Junior juega en el 73 % de las semanas; 3 de las 10 semanas de final caen en diciembre y se mezclaban con el pico decembrino |

## 2026-12-14: Fase 4, pre-registro y modelos base

| # | Decisión | Alternativa descartada | Motivo |
|---|---|---|---|
| D38 | Seis modelos base: semana anterior, media de 4 semanas (la práctica actual del mundo sintético), misma semana del año pasado, media de la misma semana en 3 años, AutoETS y AutoTheta con temporada de 52 semanas | Incluir AutoARIMA estacional y Chronos | AutoARIMA con 52 rezagos estacionales se quedó sin memoria («bad allocation») aun con 30 tiendas; Chronos exige PyTorch y GPU para 300 series × 12 orígenes. Ambos quedan como limitación. AutoETS por tienda sí corrió, pero tardó 13,8 horas (300 tiendas × 12 orígenes, 4 procesos) |
| D39 | Los 12 orígenes son los últimos posibles, cada 4 semanas: el periodo evaluado es 2025 completo (Carnaval, diciembre y la final de junio) | Orígenes repartidos desde 2022 | Evaluar con más historia disponible es lo realista, y 2025 contiene todos los eventos; con 156 semanas mínimas el primer origen posible era 2022 de todos modos |
| D40 | Para los modelos simples, P10 y P90 salen de los cuantiles empíricos de sus propios errores en las 104 semanas previas al origen, por serie y horizonte | Suponer errores normales | No asume simetría: la venta de una tienda tiene cola derecha y piso en cero |
| D41 | Métrica principal del pre-registro: pinball promedio de P10, P50 y P90 por tienda, horizontes 1 a 4, contra la venta observada; el mejor modelo base fija la vara de H1 | WAPE del P50 | El proyecto entrega rangos, no un número; la pinball castiga a la vez el centro y el ancho. El WAPE se reporta como secundaria |
| D42 | El pre-registro (`PREREGISTRO.md`) se subió a GitHub en un commit propio antes de correr cualquier modelo; los cambios posteriores solo como enmienda fechada | Fijar umbrales al escribir el informe | La historia de git prueba el orden y evita ajustar la meta a los resultados |
| D43 | Enmienda 1 del pre-registro (2026-12-16): la métrica principal pasa de horizontes 1-4 a 1-8; H1 se reporta con ambas. El mejor modelo base pasa de AutoETS (3,576; umbral 3,218) a AutoTheta (3,761; umbral 3,385) | Mantener 1-4 y anotarlo como limitación | Con el último origen el 2025-11-10, los horizontes 1-4 solo ven una de las cuatro semanas de diciembre, la de mayor venta y mayor sesgo. Se decidió tras ver los modelos base y antes de entrenar la Fase 5; las métricas se recalcularon con `--metrics-only` desde los pronósticos guardados, sin reentrenar |

## 2026-12-16: Fase 5, pronóstico por cuantiles

| # | Decisión | Alternativa descartada | Motivo |
|---|---|---|---|
| D44 | Clima de la semana pronosticada: normal de esa semana (ERA5 1991-2018) en todos los horizontes y, solo en el horizonte 1, el pronóstico archivado real de Open-Meteo (desde 2024). El observado queda para la cota superior de H7. Decisión del autor | Solo clima normal; clima observado | El pronóstico real solo llega a 7 días y empieza en 2024; nadie conoce el clima de dentro de 6 semanas. Correlación del pronóstico semanal con lo observado: 0,63, sesgo de -1 °C |
| D45 | Corrección de agotados con una binomial negativa censurada (EM aproximado, efecto fijo por tienda, dispersión por tipo): las semanas agotadas se reemplazan por E[D \| D >= inventario]. Cada evento entra solo y por tipo de tienda. Decisión del autor | Excluir semanas agotadas; factor fijo | Con todos los datos recupera diciembre +61 % (verdad +60 %), Carnaval +29,5 % (+30 %) y el 98 % de la demanda escondida en semanas agotadas; sin corrección, diciembre +51 % y Carnaval +23 % |
| D46 | Final y cuadrangulares del Junior solo como variables con horizonte de hasta 2 semanas; el resto del calendario (incluido el fixture del Junior y si juega de local) en todos los horizontes | Todo el calendario en todos los horizontes | Las fechas de liga se publican con meses de anticipación, pero si el Junior llega a la final solo se sabe al final de los cuadrangulares |
| D47 | LightGBM global por cuantil y horizonte, con el objetivo dividido por el nivel de la tienda (media de 13 semanas + 1); hiperparámetros fijos en `config/models.yaml`, sin ajuste sobre 2025 | Un modelo por tienda; ajuste de hiperparámetros por validación | 300 tiendas con 7 años no alcanzan para modelos por tienda; ajustar hiperparámetros mirando 2025 contaminaría la evaluación pre-registrada |
| D48 | Calibración conformal por cuantiles (CQR): se entrena hasta 26 semanas antes del origen y esas 26 semanas calibran el rango por horizonte | Conformal con los errores de orígenes anteriores | Funciona desde el primer origen y las 26 semanas ya están observadas en el origen; cuesta entrenar con medio año menos de historia |
| D49 | Se usa la API nativa de LightGBM (`lgb.train`) | Envoltura `LGBMRegressor` | La envoltura no detectaba scikit-learn de forma intermitente en Windows |

## 2026-12-17: Fase 6, coherencia tienda → localidad → ciudad

| # | Decisión | Alternativa descartada | Motivo |
|---|---|---|---|
| D50 | Escenarios conjuntos con cópula empírica: cada tienda se vuelve una distribución completa interpolando P10-P50-P90 (colas con la pendiente vecina, piso en cero) y la dependencia sale de los PIT de las 26 semanas de calibración, en los 8 horizontes (208 escenarios). Localidad y ciudad son la suma de cada escenario. Decisión del autor | MinT sobre el P50 con rangos calibrados por nivel; sumar cuantiles | Coherencia por construcción y escenarios reutilizables en las Fases 8 y 9. La Fase 5 se volvió a correr para guardar los pronósticos de calibración; sus métricas salieron idénticas |
| D51 | Choque común: cada escenario se multiplica por exp(σ·z), z normal común a las tiendas; σ es el menor valor (grilla de 0,5 %) con el que la ciudad cubre al menos 80 % en las semanas de calibración, dejando fuera cada fecha al simularla. Decisión del autor | Conformal por nivel; dejar la cópula sola | Sin él la ciudad cubría 67 % en 2025. Con él, 73 %: mejora pero no llega a 80 %, y se reporta así. σ quedó entre 1 % y 3 % |
| D52 | Los contrastes "tiendas independientes" y "suma de cuantiles" se calculan y se muestran siempre | Mostrar solo el modelo elegido | Hacen visible por qué importa la dependencia: 45 % y 100 % de cobertura en la ciudad |

## 2026-12-17: Fase 7, validación formal

| # | Decisión | Alternativa descartada | Motivo |
|---|---|---|---|
| D53 | Diebold-Mariano por localidad: pérdida = pinball media de sus tiendas; los horizontes se promedian por origen (12 datos), corrección de Harvey-Leybourne-Newbold, t con n-1 g.l., una cola; Newey-West con 1 rezago al promediar h 1-8 (orígenes vecinos comparten semanas). Holm sobre las 5 localidades. Se reporta también la prueba en cada localidad y horizonte (Holm sobre todas) | Solo la versión por horizonte | El pre-registro dice «por localidad y horizonte» y la vara cuenta localidades. Con 12 datos por prueba la versión por horizonte tiene poca potencia: frente a AutoETS en h 1-4 pasa 1 de 20. Se muestran las dos lecturas |
| D54 | Intervalos de los efectos con errores estándar agrupados por semana (sándwich), efecto fijo de tienda perfilado; ajuste con las 365 semanas y el partido de local del Junior abierto por localidad | Errores que suponen independencia; bootstrap | Con datos reales las tiendas comparten choques semanales. Aquí salen casi iguales a los ingenuos. El bootstrap con 300 tiendas × 365 semanas costaría horas |
| D55 | H7 en h = 1, todas las semanas con pronóstico archivado (102), reentrenando cada 4 semanas; se agrega una tercera versión «solo normal» | Solo los 12 orígenes de 2025 | El pre-registro pide las semanas de 2024-2025 con pronóstico. La tercera versión mide lo que aporta el pronóstico frente a la normal climatológica |
| D56 | Sensibilidad con 5 escenarios (efectos ×0,5 y ×1,5, agotados 5 % y 25 %, ruido ×1,5), un supuesto a la vez, misma semilla, 6 de los 12 orígenes (índices impares: incluyen Carnaval y diciembre); AutoTheta y media de 4 semanas como base. Decisión del autor | 3 escenarios con 12 orígenes; solo agotados | Cubre las dos dudas principales (tamaño de los efectos y de los agotados) en ~2,5 h de cómputo |

## 2026-12-17: Fase 8, regla de despacho

| # | Decisión | Alternativa descartada | Motivo |
|---|---|---|---|
| D57 | Costos en unidades relativas: sobrante = 1, faltante = r; base r = 4 (τ* = 0,8), sensibilidad con r = 2, 3, 4, 6, 9. Decisión del autor | Pesos con fuentes públicas; sin costos | No inventa precios y muestra dónde cambiaría la conclusión. Queda marcado como supuesto |
| D58 | Igualar el servicio por fill rate (demanda atendida ÷ demanda verdadera). Decisión del autor | Semanas sin agotado | Pesa cuántas cajas faltan, no solo si faltó alguna |
| D59 | Pronósticos a h = 1 para las 52 semanas de 2025, reentrenando NB y LightGBM cada 4 semanas con el mismo esquema conformal de la Fase 5 | Usar los 12 orígenes de la evaluación | A h = 1 esos orígenes dan 12 semanas y ninguna de diciembre; el despacho se decide una semana antes |
| D60 | La práctica actual usa k = 1,68, el factor con que el generador fijó el inventario; además se compara contra su mejor k elegido mirando 2025, y la regla usa τ = r/(1+r) sin ajustar | Comparar solo contra k = 1,68 | Una comparación justa le da a la práctica actual su mejor versión posible, aunque en la realidad ese k no se conoce de antemano. El intervalo del ahorro sale de remuestrear semanas completas |
