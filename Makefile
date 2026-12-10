PYTHON ?= .venv/bin/python
DATASET ?= resources/datasets/construction-ppe
WEIGHTS ?= resources/pretrained/yolo26n.pt
CHECKPOINT ?=
DEVICE ?= auto

.PHONY: setup doctor dataset-check dataset-prepare weights train-smoke train resume-training evaluate test lint format

setup:
	python3.12 -m venv .venv
	$(PYTHON) -m pip install -r requirements.txt
	npm --prefix frontend ci

doctor:
	$(PYTHON) -c 'import platform, torch; from ai.training.runtime import select_device; print(platform.platform(), torch.__version__, torch.backends.mps.is_built(), torch.backends.mps.is_available(), select_device())'

dataset-check:
	$(PYTHON) -m ai.datasets.prepare

dataset-prepare:
	$(PYTHON) -m ai.datasets.prepare --output "$(DATASET)"

weights:
	$(PYTHON) -m ai.training.download_weights "$(WEIGHTS)"

train-smoke:
	$(PYTHON) -m ai.training.train --smoke --device "$(DEVICE)"

train:
	$(PYTHON) -m ai.training.train --device "$(DEVICE)"

resume-training:
	test -n "$(CHECKPOINT)"
	$(PYTHON) -m ai.training.train --resume "$(CHECKPOINT)" --device "$(DEVICE)"

evaluate:
	test -n "$(CHECKPOINT)"
	$(PYTHON) -m ai.training.evaluate "$(CHECKPOINT)" --output "experiments/evaluation-$$(date -u +%Y%m%dT%H%M%SZ)" --device "$(DEVICE)"

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check ai backend tests

format:
	$(PYTHON) -m ruff format ai backend tests

.PHONY: db-up migrate backend

db-up:
	docker compose up -d --wait postgres

migrate:
	$(PYTHON) -m alembic upgrade head

backend:
	$(PYTHON) -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765

.PHONY: frontend
frontend:
	npm --prefix frontend run dev

.PHONY: benchmark dataset-explore
benchmark:
	test -n "$(CHECKPOINT)" && test -n "$(IMAGE)"
	$(PYTHON) -m ai.training.benchmark "$(CHECKPOINT)" "$(IMAGE)" --device "$(DEVICE)"

dataset-explore:
	$(PYTHON) -m ai.datasets.explore --data "$(DATASET)"

.PHONY: dev stop
dev:
	$(PYTHON) scripts/services.py start

stop:
	$(PYTHON) scripts/services.py stop

.PHONY: publish-model
publish-model:
	test -n "$(EXPERIMENT)"
	$(PYTHON) -m ai.training.publish "$(EXPERIMENT)"
