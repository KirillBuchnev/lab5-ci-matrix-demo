PY ?= python3
PYTHONPATH := .

SERVICES := user_service order_service gateway
REGISTRY ?= lab5
TAG ?= local
VENV ?= .venv
BIN := $(VENV)/bin
EVENT ?= push

.PHONY: all venv lint format test audit images up down pipeline pipeline-pr clean

all: lint test images

venv:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q --upgrade pip
	@for s in $(SERVICES); do \
		echo "== install $$s"; \
		$(BIN)/pip install -q -r services/$$s/requirements-dev.txt || exit 1; \
	done

lint:
	$(BIN)/ruff check services
	$(BIN)/ruff format --check services

format:
	$(BIN)/ruff format services
	$(BIN)/ruff check --fix services

test:
	@for s in $(SERVICES); do \
		echo "== test $$s"; \
		(cd services/$$s && ../../$(BIN)/pytest) || exit 1; \
	done

audit:
	@for s in $(SERVICES); do \
		echo "== audit $$s"; \
		$(BIN)/pip-audit -r services/$$s/requirements.txt || exit 1; \
	done

images:
	@for s in $(SERVICES); do \
		docker build -t $(REGISTRY)/$$s:$(TAG) services/$$s || exit 1; \
	done

up:
	REGISTRY=$(REGISTRY) TAG=$(TAG) docker compose up -d --build

down:
	REGISTRY=$(REGISTRY) TAG=$(TAG) docker compose down

# Локальный прогон пайплайна: те же стадии, что в .github/workflows/ci.yml
pipeline:
	$(BIN)/python scripts/local_pipeline.py --event $(EVENT)

pipeline-pr:
	$(BIN)/python scripts/local_pipeline.py --event pull_request

clean:
	rm -rf $(VENV) .pytest_cache
	find services -name __pycache__ -type d -prune -exec rm -rf {} +
	find services -name coverage.xml -o -name .coverage | xargs -r rm -f
