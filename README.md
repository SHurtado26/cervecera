# Cervecera: pronóstico probabilístico de demanda y reposición en Barranquilla

> **Estado: Fase 8 (regla de despacho, en revisión; falta la réplica con Favorita).** Ninguna cifra de este
> repositorio debe leerse como resultado hasta que aparezca en la sección «Resultados»,
> generada por código del propio repositorio.

## Pregunta de negocio

¿Cuántas cajas de cerveza necesita cada zona y cada tienda de Barranquilla cada semana,
con qué rango de incertidumbre, y cuánto inventario de seguridad conviene llevar según
el nivel de servicio que se quiera garantizar?

El proyecto no entrega solo un pronóstico: entrega una **cantidad a despachar por tienda**
y un **contrato de datos** (`outputs/handoff/`) que consumirá un segundo proyecto de
optimización de rutas.

## Honestidad de datos

No hay datos reales de ventas de ninguna cervecera. Este proyecto no está afiliado a
Bavaria, AB InBev ni a ninguna otra empresa. Se construye en tres capas:

| Capa | Qué es | Origen |
|---|---|---|
| A | Clima, calendario, Carnaval, población, ubicación de tiendas | Público y real (fuente y fecha en `data/raw/`) |
| B | Ventas por tienda y semana | **Sintético**, con efectos verdaderos fijados en `config/generator.yaml` |
| C | Validación | Se mide si el modelo recupera los efectos verdaderos y si sus intervalos cumplen la cobertura |

Además, el mismo método se prueba sobre un dataset **real** de ventas minoristas de
licores, vino y cerveza (Corporación Favorita, Ecuador), para mostrar que funciona fuera
del mundo sintético.

Cada tabla y gráfico indica si su dato es sintético, público o derivado.

## Cómo ejecutar

```bash
make venv       # crea .venv
make install    # instala dependencias de desarrollo
make test       # corre las pruebas
make help       # lista todos los objetivos
```

En Windows se necesita GNU make (`winget install ezwinports.make`) y Git Bash.

## Estructura

```
config/        parámetros del generador, variables y experimento (YAML)
data/          raw (público), synthetic (generado), processed, external (Favorita, no se sube)
src/           generator, features, models, hierarchy, decision, scenarios, export, mcp_server
notebooks/     narrativa en español
dashboard/     HTML + JS + SVG
tests/         pytest
outputs/       handoff/ (contrato para el Proyecto 2) y registro de experimentos
docs/          plan de trabajo y registro de decisiones
```

## Libro del proyecto

**https://shurtado26.github.io/cervecera/**: los notebooks con sus gráficos, la metodología y
los hallazgos, en formato Jupyter Book. Se publica solo en cada push a `main`
(`.github/workflows/deploy-book.yml`). Para construirlo en local: `pip install "jupyter-book<2"`
y `jupyter-book build .`.

## Notebooks (se ven en GitHub con sus salidas)

- [01 · Datos públicos de Barranquilla](notebooks/01_datos_publicos.ipynb): clima, pronóstico archivado, calendario, DANE y población.
- [02 · Generador con verdad conocida](notebooks/02_generador.ipynb): efectos verdaderos, tiendas, ventas y agotados (sintético).
- [03 · Análisis exploratorio](notebooks/03_eda.ipynb): ventas por zona, temporada, clima, eventos y agotados, y cuánto se aleja la lectura descriptiva de la verdad (sintético).
- [04 · Modelos base](notebooks/04_modelos_base.ipynb): seis modelos simples evaluados con origen móvil sobre 2025; el mejor es la vara del [pre-registro](PREREGISTRO.md) (sintético).
- [05 · Pronóstico por cuantiles](notebooks/05_cuantiles.ipynb): LightGBM por cuantiles con calibración conformal y corrección de agotados por binomial negativa censurada (sintético).
- [06 · Tiendas, localidades y ciudad](notebooks/06_jerarquia.ipynb): escenarios conjuntos de las 300 tiendas con cópula empírica y choque común; localidad y ciudad cuadran por construcción (sintético).
- [07 · Validación](notebooks/07_validacion.ipynb): Diebold-Mariano con Holm, recuperación de efectos con intervalos, valor del pronóstico del clima y sensibilidad a los supuestos del generador (sintético; clima real).
- [08 · Cuántas cajas despachar](notebooks/08_despacho.ipynb): regla por cuantiles (vendedor de periódicos) contra la práctica actual a igual fill rate; 25,5 % menos de costo (sintético).

## Plan y decisiones

- Plan por fases: [docs/plan.md](docs/plan.md)
- Decisiones de diseño tomadas y por qué: [docs/decisiones.md](docs/decisiones.md)

## Resultados

Pendiente. Se llenará solo con cifras generadas por `make train` y `make export`.

## Autor

Santiago Hurtado Jiménez, Ciencia de Datos, Universidad del Norte (Barranquilla).
