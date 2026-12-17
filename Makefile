# Makefile del proyecto cervecera.
# Uso: make help
# En Windows funciona con GNU make (winget install ezwinports.make) y Git Bash.

ifeq ($(OS),Windows_NT)
  VENV_PY := .venv/Scripts/python.exe
else
  VENV_PY := .venv/bin/python
endif

# Si existe el entorno virtual se usa; si no (por ejemplo en CI), el python del sistema.
PY ?= $(if $(wildcard $(VENV_PY)),$(VENV_PY),python)

.PHONY: help venv install lint test download exog data generate baselines quantile hierarchy validate sensitivity dispatch notebooks train export dashboard clean

help:
	@echo "Objetivos disponibles:"
	@echo "  make venv       crea el entorno virtual .venv"
	@echo "  make install    instala el paquete con dependencias de desarrollo"
	@echo "  make lint       revisa estilo con ruff"
	@echo "  make test       corre las pruebas con pytest"
	@echo "  make download   descarga datos públicos a data/raw (Fase 1)"
	@echo "  make exog       construye tablas exógenas y gráficos QC desde data/raw"
	@echo "  make data       download + exog"
	@echo "  make generate   calibra con el DANE y genera ventas sintéticas (Fase 2)"
	@echo "  make baselines  evalúa los modelos base con origen móvil (Fase 4)"
	@echo "  make quantile   cuantiles, conformal y corrección de agotados (Fase 5)"
	@echo "  make hierarchy  escenarios coherentes tienda-localidad-ciudad (Fase 6)"
	@echo "  make dispatch   regla de despacho contra la práctica actual (Fase 8)"
	@echo "  make notebooks  ejecuta los notebooks y guarda sus salidas"
	@echo "  make validate   Diebold-Mariano, efectos y valor del clima (Fase 7)"
	@echo "  make sensitivity regenera datos con otros supuestos y reevalúa (~2,5 h)"
	@echo "  make export     escribe outputs/handoff (Fase 10, pendiente)"
	@echo "  make dashboard  construye el dashboard (Fase 11, pendiente)"
	@echo "  make clean      borra datos derivados regenerables"

venv:
	python -m venv .venv

install:
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -e ".[dev,data,models]"

lint:
	$(PY) -m ruff check src tests

test:
	$(PY) -m pytest

download:
	$(PY) -X utf8 -m src.features.download
	$(PY) -X utf8 -m src.features.geography --download

exog:
	$(PY) -X utf8 -m src.features.exogenous
	$(PY) -X utf8 -m src.features.geography
	$(PY) -X utf8 -m src.features.qc

data: download exog

generate:
	$(PY) -X utf8 -m src.generator.calibration
	$(PY) -X utf8 -m src.generator.simulate

baselines:
	$(PY) -X utf8 -m src.models.baselines

quantile:
	$(PY) -X utf8 -m src.models.quantile

hierarchy:
	$(PY) -X utf8 -m src.hierarchy.reconcile

validate:
	$(PY) -X utf8 -m src.evaluation.effects
	$(PY) -X utf8 -m src.evaluation.weather_value
	$(PY) -X utf8 -m src.evaluation.validate

sensitivity:
	$(PY) -X utf8 -m src.evaluation.sensitivity

dispatch:
	$(PY) -X utf8 -m src.decision.weekly_forecast
	$(PY) -X utf8 -m src.decision.dispatch

notebooks:
	$(PY) -m nbconvert --to notebook --execute --inplace notebooks/*.ipynb

# Los objetivos siguientes fallan a propósito hasta que su fase esté implementada,
# para que nadie crea que produjeron algo.
train export dashboard:
	@echo "make $@: pendiente, ver docs/plan.md." && exit 1

clean:
	$(PY) -c "import pathlib, shutil; [shutil.rmtree(p) if p.is_dir() else p.unlink() for d in ('data/synthetic', 'data/processed') for p in pathlib.Path(d).iterdir() if p.name != '.gitkeep']"
