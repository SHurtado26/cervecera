# Diccionario de datos: Capa A (datos públicos reales)

Se genera con `make exog` a partir de `data/raw/`. Ninguna tabla de esta página es sintética.

## Fuentes

| Archivo crudo | Fuente | Licencia | Descargado |
|---|---|---|---|
| `weather/openmeteo_era5_daily.json` | [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api), modelo ERA5, celda de Barranquilla (10.93 N, 74.77 O), 1981-01-01 a 2026-12-06 | CC BY 4.0, «Weather data by Open-Meteo.com»; incluye información de Copernicus C3S | 2026-12-13 |
| `weather/openmeteo_previous_runs_hourly.json` | [Open-Meteo Previous Model Runs API](https://open-meteo.com/en/docs/previous-runs-api): pronóstico emitido 1 a 7 días antes, 2024-01-01 a 2026-12-06 | CC BY 4.0 | 2026-12-13 |
| `dane/anex-EMC-SeriesIndiceEmpalmados-sep2026.xlsx` | [DANE, Encuesta Mensual de Comercio](https://www.dane.gov.co/index.php/estadisticas-por-tema/comercio-interno/encuesta-mensual-de-comercio-emc), índices empalmados, hoja 1.2 | Datos abiertos DANE, con cita de la fuente | 2026-12-13 |
| `calendar/international_results.csv` | [martj42/international_results](https://github.com/martj42/international_results) | CC0 1.0 | 2026-12-13 |
| `calendar/junior_matches.csv` | ESPN, `site.api.espn.com/apis/site/v2/sports/soccer/{liga}/teams/4815/schedule` (2019-2026) | Sin licencia declarada; solo hechos de calendario (D35) | 2026-12-13 |
| `geo/osm_estadios.json` | OpenStreetMap vía Overpass (ways 201775192 y 201777372) | ODbL 1.0 | 2026-12-13 |
| `calendar/carnaval_exceptions.csv` | Ingresado a mano; fuente de prensa por fila (Semana, Infobae, Portafolio) | — | 2026-12-13 |

La URL exacta, la fecha y hora de descarga y el hash SHA-256 de cada archivo están en su
`<archivo>.meta.json`. Una prueba falla si un archivo crudo cambia después de descargarse.

## `data/processed/exog_daily.parquet`: una fila por día

| Columna | Tipo | Descripción |
|---|---|---|
| date | fecha | día |
| tmax_c, tmean_c | float | temperatura máxima y media a 2 m (°C), ERA5 |
| precip_mm | float | lluvia del día (mm), ERA5 |
| holiday, holiday_name | bool, str | festivo de Colombia (librería `holidays`, con Ley Emiliani) |
| bridge_day | bool | sábado, domingo y festivo de un puente (festivo en lunes o viernes) |
| carnaval_day | bool | sábado a martes de Carnaval; falso en 2021 (virtual); 2022 usa la fecha aplazada |
| quincena_day | bool | día 15 o último día del mes |
| colombia_match | bool | partido de la Selección Colombia masculina de mayores |
| junior_match, junior_playoff, junior_final | bool | partido del Junior; de fase final (cuadrangular, cuartos, semifinal o final); final |
| junior_home_zone | str | localidad del estadio si el Junior jugó de local en Barranquilla, si no vacío |
| colombia_official_match | bool | lo mismo, sin amistosos (eliminatorias, Copa América, Mundial) |

## `data/processed/exog_weekly.parquet`: una fila por semana (lunes a domingo)

| Columna | Descripción |
|---|---|
| week_start | lunes de la semana |
| tmax_mean_c, tmean_mean_c | promedio semanal de la máxima y la media diarias (°C) |
| precip_mm_week | lluvia total de la semana (mm) |
| heat_excess_c | max(tmax_mean_c − umbral, 0); el umbral sale de `config/generator.yaml` |
| rainy_week | precip_mm_week ≥ umbral de `config/generator.yaml` |
| holiday_days, holiday_week | número de festivos y si hay al menos uno |
| bridge_saturdays, bridge_week | el puente se asigna a la semana que contiene su sábado |
| carnaval_days, carnaval_week | días de Carnaval en la semana (el Carnaval ocupa dos semanas) |
| pre_carnaval_week | la semana anterior a la primera semana de Carnaval |
| quincena_days, quincena_week | días de quincena en la semana |
| colombia_matches, match_week | partidos de la Selección en la semana |
| colombia_official_matches, official_match_week | lo mismo, sin amistosos |
| junior_matches, junior_match_week | partidos del Junior en la semana (cualquier torneo) |
| junior_playoffs, junior_playoff_week; junior_finals, junior_final_week | partidos de fase final; partidos de final |
| junior_home_<localidad>, junior_home_week | el Junior jugó de local en un estadio de esa localidad (Metropolitano: metropolitana; Romelio Martínez: norte_centro_historico) |
| iso_week, year | semana ISO y año del lunes |

## `data/processed/weather_forecast_weekly.parquet`: pronóstico a 1 semana

Pronóstico de la semana siguiente tal como se conocía el domingo anterior: el lunes con
1 día de anticipación, el martes con 2 y así hasta el domingo, con 7. Solo se incluyen las
semanas cuyos 7 días tienen las 24 horas pronosticadas (150 semanas, 2024 a 2026).

| Columna | Descripción |
|---|---|
| week_start | lunes de la semana pronosticada |
| tmax_mean_fc_c | máxima media pronosticada (°C) |
| precip_mm_week_fc | lluvia total pronosticada (mm) |

## `data/processed/dane_emc_alcohol_monthly.parquet`

| Columna | Descripción |
|---|---|
| month | primer día del mes (enero de 2013 a septiembre de 2026) |
| index_real | índice de ventas reales, base 2019 = 100, línea «Bebidas alcohólicas, cigarros, cigarrillos y productos del tabaco», total nacional. Cifras provisionales |

`dane_alcohol_seasonal_factors.csv`: factor estacional mensual descriptivo (índice ÷ media
móvil centrada de 12 meses), sin 2020-2021.

## Limitaciones conocidas

- ERA5 es un reanálisis con grilla de unos 25 km, no una estación meteorológica: suaviza los
  extremos locales.
- El pronóstico archivado es en promedio 0,99 °C más frío que ERA5 (n = 150 semanas). Es
  una diferencia de modelo y grilla; los modelos que usen pronóstico deben aprenderla, no
  corregirla a mano.
- El índice del DANE es nacional e incluye tabaco: sirve para la forma estacional, no para
  niveles de Barranquilla ni de cerveza sola.
- No hay fuente abierta citable para los partidos del Junior: no se incluyen.
- Google Trends no se usa: la única vía programática (pytrends) no es oficial.

## Geografía (mejora 3)

| Archivo | Fuente | Licencia |
|---|---|---|
| `data/raw/geo/osm_localidades.json` | OpenStreetMap vía Overpass: relaciones admin_level=8 de las 5 localidades | ODbL 1.0, © colaboradores de OpenStreetMap |
| `data/external/ghsl/GHS_POP_E2020_GLOBE_R2023A_4326_3ss_V1_0_R8_C11.zip` (no va en git, 21 MB) | [JRC GHS-POP R2023A](https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php), época 2020, 3 segundos de arco, personas por celda | CC BY 4.0, © Unión Europea. Cita: Pesaresi et al. (2024), https://doi.org/10.1080/17538947.2024.2390454 |

### `data/processed/population_grid.parquet`: una fila por celda poblada (~90 m)

| Columna | Descripción |
|---|---|
| lon, lat | centro de la celda (WGS84) |
| pop | personas estimadas en la celda, 2020 |
| zone_id | localidad que contiene el centro de la celda |

### `data/processed/population_by_zone.csv`

| zone_id | Población GHSL 2020 | Proporción | Área (km²) |
|---|---|---|---|
| norte_centro_historico | 343.408 | 29,5 % | 27,6 |
| suroccidente | 309.232 | 26,5 % | 38,5 |
| suroriente | 238.390 | 20,4 % | 17,5 |
| metropolitana | 179.002 | 15,4 % | 11,4 |
| riomar | 95.923 | 8,2 % | 11,4 |
| **Total** | **1.165.955** | | **106,4** |

Validación: el censo DANE 2018 ajustado da 1.206.319 habitantes (ASIS Barranquilla 2023,
MinSalud). GHSL queda 3,3 % por debajo. El área suma 106 km² frente a los 166 km² del
distrito, porque los polígonos de OSM de las localidades no cubren toda la zona rural y de
agua del distrito.

### Cambios a la tabla semanal (decisiones D20-D23)

- `heat_excess_c` usa 32 °C y `rainy_week` usa 60 mm (desde `config/generator.yaml`).
- `december_days`, `december_week`: la semana tiene 4 o más días de diciembre.
