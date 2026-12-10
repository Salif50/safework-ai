PYTHON ?= .venv/bin/python
DATASET ?= resources/datasets/construction-ppe
WEIGHTS ?= resources/pretrained/yolo26n.pt
CHECKPOINT ?=
DEVICE ?= auto

.PHONY: help setup doctor check test lint format \
	dataset-check dataset-prepare dataset-explore weights \
	train-smoke train resume-training evaluate benchmark publish-model \
	db-up migrate backend frontend dev stop

help: ## Afficher les commandes disponibles
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

setup: ## Créer .venv, installer dépendances Python et Frontend
	python3.12 -m venv .venv
	$(PYTHON) -m pip install -r requirements.txt
	npm --prefix frontend ci

doctor: ## Vérifier Python, PyTorch et l’accélération matérielle (MPS/CUDA/CPU)
	$(PYTHON) -c 'import platform, torch; from ai.training.runtime import select_device; print(platform.platform(), torch.__version__, torch.backends.mps.is_built(), torch.backends.mps.is_available(), select_device())'

check: lint test ## Lancer lint + tests + build frontend (identique à la CI)
	npm --prefix frontend run build

test: ## Exécuter la suite de tests pytest
	$(PYTHON) -m pytest

lint: ## Vérifier le code Python avec Ruff
	$(PYTHON) -m ruff check ai backend tests scripts

format: ## Formater le code Python avec Ruff
	$(PYTHON) -m ruff format ai backend tests scripts

dataset-check: ## Auditer l’archive locale Construction-PPE
	$(PYTHON) -m ai.datasets.prepare

dataset-prepare: ## Préparer la copie de travail du dataset (train/val/test)
	$(PYTHON) -m ai.datasets.prepare --output "$(DATASET)"

dataset-explore: ## Générer les figures exploratoires du dataset
	$(PYTHON) -m ai.datasets.explore --data "$(DATASET)"

weights: ## Télécharger les poids pré-entraînés YOLO26n
	$(PYTHON) -m ai.training.download_weights "$(WEIGHTS)"

train-smoke: ## Lancer un entraînement smoke-test rapide
	$(PYTHON) -m ai.training.train --smoke --device "$(DEVICE)"

train: ## Lancer un entraînement complet YOLO26
	$(PYTHON) -m ai.training.train --device "$(DEVICE)"

resume-training: ## Reprendre un entraînement depuis CHECKPOINT=<path>
	test -n "$(CHECKPOINT)"
	$(PYTHON) -m ai.training.train --resume "$(CHECKPOINT)" --device "$(DEVICE)"

evaluate: ## Évaluer CHECKPOINT=<path> sur le jeu de test interne réservé
	test -n "$(CHECKPOINT)"
	$(PYTHON) -m ai.training.evaluate "$(CHECKPOINT)" --output "experiments/evaluation-$$(date -u +%Y%m%dT%H%M%SZ)" --device "$(DEVICE)"

benchmark: ## Mesurer la latence de CHECKPOINT=<path> sur IMAGE=<path>
	test -n "$(CHECKPOINT)" && test -n "$(IMAGE)"
	$(PYTHON) -m ai.training.benchmark "$(CHECKPOINT)" "$(IMAGE)" --device "$(DEVICE)"

publish-model: ## Publier un checkpoint vérifié (EXPERIMENT=<name>)
	test -n "$(EXPERIMENT)"
	$(PYTHON) -m ai.training.publish "$(EXPERIMENT)"

db-up: ## Démarrer PostgreSQL 16 via Docker Compose
	docker compose up -d --wait postgres

migrate: ## Appliquer les migrations Alembic sur PostgreSQL
	$(PYTHON) -m alembic upgrade head

backend: ## Démarrer l’API FastAPI seule avec rechargement automatique
	$(PYTHON) -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765 --reload --reload-dir backend --reload-dir ai

frontend: ## Démarrer le serveur de développement Vite
	npm --prefix frontend run dev

dev: ## Démarrer PostgreSQL + migrations + Backend (--reload) + Frontend
	$(PYTHON) scripts/services.py start

stop: ## Arrêter tous les services locaux
	$(PYTHON) scripts/services.py stop
