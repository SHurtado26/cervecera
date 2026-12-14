# Contrato de datos hacia el Proyecto 2 (rutas)

> Borrador. `contract_version` todavía no publicado; la versión 1.0.0 sale en la Fase 10
> junto con `tests/test_contract.py`.

El Proyecto 2 solo lee `outputs/handoff/`. No lee notebooks ni modelos.

Archivos previstos: `stores.parquet`, `demand_forecast.parquet`, `daily_profile.parquet`,
`scenario_catalog.json`, `manifest.json`. Unidad única: cajas.

Regla de coherencia (decisión D10): las sumas de tienda cuadran con la zona en la media y
el P50 reconciliados. P10 y P90 de zona se calculan sumando trayectorias muestrales, porque
los cuantiles no se suman.

Punto de extensión previsto: recalcular `order_qty` cuando el Proyecto 2 devuelva las
tiendas que no pudieron visitarse a tiempo.
