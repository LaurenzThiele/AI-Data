# One-command reproducibility: `make all` rebuilds everything from raw data.
RES ?= 4
UV  ?= uv
RUN := $(UV) run

.PHONY: help setup lint format typecheck test coverage download grid rasters layers score validate export docs figures pipeline web web-dev all clean

help:  ## Show targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-12s %s\n", $$1, $$2}'

setup:  ## Install Python (uv) and web (npm) dependencies
	$(UV) sync
	cd web && npm ci

lint:  ## Ruff lint + format check + mypy
	$(RUN) ruff check pipeline notebooks
	$(RUN) ruff format --check pipeline notebooks
	$(RUN) mypy

format:  ## Auto-format Python code
	$(RUN) ruff format pipeline notebooks
	$(RUN) ruff check --fix pipeline notebooks

test:  ## Run unit tests
	$(RUN) pytest

coverage:  ## Unit tests with coverage report
	$(RUN) pytest --cov=dcsite --cov-report=term-missing --cov-report=xml

download:  ## Download / verify all sources (cached, checksummed)
	$(RUN) dcsite download

grid:  ## Build the land H3 grid
	$(RUN) dcsite grid --res $(RES)

rasters:  ## Derive physical rasters (temperature, aridity, solar, ...)
	$(RUN) dcsite rasters

layers: grid rasters  ## Aggregate all indicators to H3
	$(RUN) dcsite layers --res $(RES)

score:  ## Normalise, constrain, weight and rank
	$(RUN) dcsite score --res $(RES)

validate:  ## Validation, sensitivity and correlation analysis
	$(RUN) dcsite validate --res $(RES)
	$(RUN) python notebooks/build_notebooks.py

export:  ## Export compact web assets
	$(RUN) dcsite export --res $(RES)

docs:  ## Regenerate docs/data-sources.md from the registry
	$(RUN) dcsite docs

figures:  ## QA quick-look maps for every indicator
	$(RUN) dcsite figures --res $(RES)

pipeline: download layers figures score validate export docs  ## Full data pipeline

web:  ## Build the static web app into web/dist
	cd web && ([ -d node_modules ] || npm ci) && npm run build

web-dev:  ## Run the web app locally
	cd web && npm run dev

all: pipeline web  ## Rebuild everything from raw data

clean:  ## Remove derived data (keeps raw downloads)
	rm -rf data/interim data/processed/*.parquet data/processed/*.csv web/dist
