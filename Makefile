.PHONY: setup build run run-trained collection-api api dev test check smoke schemas simulate collect-script collect-llm freeze train evaluate benchmark reproduce

DATASET ?= data/releases/development-v1
RUN ?= development-v1
MODEL_RUN ?= $(RUN)
MODEL = artifacts/$(MODEL_RUN)/model.bundle.json
RAW ?= .antonlayer/raw
SEED ?= 73
SCRIPT_SEED ?= 74
COUNT ?= 24
LOCAL_MODEL ?= qwen3:4b-instruct

setup:
	uv sync --locked
	npm --prefix frontend ci

build:
	npm --prefix frontend run build

run: build
	uv run uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000

run-trained: build
	ANTONLAYER_MODEL_BUNDLE=$(MODEL) ANTONLAYER_DATA_DIR=.antonlayer/trained-preview uv run uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8002

collection-api: build
	ANTONLAYER_DATA_DIR=.antonlayer/collection-bank uv run uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8001

api:
	uv run uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000 --reload --reload-dir backend

dev:
	npm --prefix frontend run dev

test:
	uv run pytest -q

check:
	uv run ruff check backend dataset generators training evaluation tests scripts
	uv run ruff format --check backend dataset generators training evaluation tests scripts
	npm --prefix frontend run build

smoke:
	uv run python -m scripts.smoke

schemas:
	uv run python -m scripts.export_schema

simulate:
	uv run python -m generators.simulate --out $(RAW)/simulation --families 40 --per-family 30 --seed 42

collect-script:
	uv run python -m generators.collect script --out $(RAW)/script --count $(COUNT) --seed $(SCRIPT_SEED)

collect-llm:
	uv run python -m generators.collect llm --out $(RAW)/llm --count $(COUNT) --seed $(SEED) --model $(LOCAL_MODEL)

freeze:
	uv run python -m dataset.freeze --input $(RAW)/simulation --input $(RAW)/script --input $(RAW)/llm --out $(DATASET)

train:
	uv run python -m training.train --dataset $(DATASET) --out artifacts/$(RUN)

evaluate:
	uv run python -m evaluation.evaluate --dataset $(DATASET) --model $(MODEL) --out reports/$(RUN)

benchmark:
	uv run python -m evaluation.benchmark --model $(MODEL) --out reports/$(RUN)/latency.json

reproduce:
	uv run python -m scripts.experiment --dataset $(DATASET) --run $(RUN)

.PHONY: audit-requirements
audit-requirements:
	uv run python -m evaluation.requirements --dataset $(DATASET) --model $(MODEL) --report-dir reports/$(RUN) --out reports/$(RUN)/requirements.json
