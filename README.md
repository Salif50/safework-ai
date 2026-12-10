# SafeWork AI

**Intelligent Vision for Safer Workplaces.**

[![CI](https://github.com/Salif50/safework-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Salif50/safework-ai/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-059669.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![React + TypeScript](https://img.shields.io/badge/Frontend-React%2019%20%2B%20TypeScript-3178C6.svg)](https://react.dev/)
[![YOLO26](https://img.shields.io/badge/CV-Ultralytics%20YOLO26-111F68.svg)](https://docs.ultralytics.com/)

**SafeWork AI** est une plateforme locale et autonome de surveillance et d’analyse de la sécurité industrielle par vision par ordinateur (Computer Vision & Deep Learning). Elle détecte automatiquement les travailleurs, leurs équipements de protection individuelle (**EPI** : casque, gilet, gants, chaussures, lunettes) ainsi que les non-conformités potentielles, tout en fonctionnant **100 % en local** (accélération Apple Silicon **MPS** avec repli **CPU** automatique), sans dépendance à une API IA externe et sans reconnaissance faciale.

---

## Sommaire

1. [Fonctionnalités principales](#1-fonctionnalités-principales)
2. [Architecture du monorepo](#2-architecture-du-monorepo)
3. [Prérequis](#3-prérequis)
4. [Installation (macOS, Linux, Windows)](#4-installation-macos-linux-windows)
5. [Configuration de PostgreSQL et des variables d’environnement](#5-configuration-de-postgresql-et-des-variables-denvironnement)
6. [Téléchargement et préparation du dataset (Construction-PPE)](#6-téléchargement-et-préparation-du-dataset-construction-ppe)
7. [Entraînement, évaluation et publication du modèle YOLO26](#7-entraînement-évaluation-et-publication-du-modèle-yolo26)
8. [Résultats réellement mesurés](#8-résultats-réellement-mesurés)
9. [Démarrage de l’application (Backend & Frontend)](#9-démarrage-de-lapplication-backend--frontend)
10. [Guide d’utilisation (Caméra, Image, Vidéo, Laboratoire IA)](#10-guide-dutilisation-caméra-image-vidéo-laboratoire-ia)
11. [API REST & WebSocket](#11-api-rest--websocket)
12. [Tests, qualité et rétention des médias](#12-tests-qualité-et-rétention-des-médias)
13. [Sécurité et confidentialité](#13-sécurité-et-confidentialité)
14. [Résolution des problèmes](#14-résolution-des-problèmes)
15. [Licences, limites et roadmap](#15-licences-limites-et-roadmap)

---

## 1. Fonctionnalités principales

### Trois modes d’analyse partageant le même moteur d’inférence
- **Détection en direct (Live Detection)** : caméra intégrée MacBook ou webcam USB via OpenCV avec file de capture bornée (`maxsize=2`), flux vidéo annoté MJPEG, suivi multi-personnes **ByteTrack**, compteurs temps réel (présents, conformes, non conformes, indéterminés), FPS/latence, capture instantanée, enregistrement MP4 H.264 optionnel et alertes temps réel via WebSocket.
- **Analyse vidéo (Video Analysis)** : import drag-and-drop (`MP4`, `MOV`, `AVI`, `MKV`), traitement asynchrone en streaming sans charger la vidéo en RAM, progression réelle + temps écoulé + ETA, annulation propre, réencodage **MP4 H.264** compatible navigateur, comparaison côte à côte, liste d’incidents horodatés avec saut direct dans le lecteur vidéo et exports.
- **Analyse d’image (Image Analysis)** : import drag-and-drop (`JPG`, `JPEG`, `PNG`, `WEBP`), inférence ponctuelle sans suivi temporel, vue côte à côte, **comparateur avant/après interactif**, zoom plein écran, conformité détaillée par personne et exports.

### Moteur intelligent de conformité
- **Association spatiale par régions corporelles** : associe chaque EPI à la zone anatomique attendue d’une personne (tête pour le casque/lunettes, torse pour le gilet, mains pour les gants, pieds pour les chaussures). Un casque tenu à la main ou posé sur une table ne rend pas une personne conforme.
- **Gestion rigoureuse de l’incertitude** :
  - États par équipement : `PRESENT`, `ABSENT`, `NOT_VISIBLE`, `UNCERTAIN`.
  - États par personne : `COMPLIANT`, `NON_COMPLIANT`, `PENDING`, `UNKNOWN`.
  - Un équipement non détecté n’est **jamais** automatiquement considéré comme absent ; les chevauchements ambigus, faibles confiances et prédictions contradictoires retournent un état indéterminé.
- **Filtrage temporel & déduplication** : confirmation sur durée configurable (`confirmation_seconds`) basée sur le temps réel de la vidéo/caméra, tolérance aux pertes temporaires de suivi, déduplication des incidents persistants et clôture automatique lorsque la conformité est rétablie.

### Gestion complète, analytique et Laboratoire IA
- **Gestion des incidents** : recherche, filtres par statut/EPI/tri, pagination, vue détaillée avec **capture annotée de l’incident**, workflow (`OPEN`, `ACKNOWLEDGED`, `RESOLVED`, `FALSE_POSITIVE`), commentaires, archivage contrôlé, exports **CSV, PDF et JSON**.
- **Notifications persistantes & alertes** : centre de notifications dans l’en-tête avec compteur non lu, toasts temps réel, alerte sonore WebAudio configurable avec cooldown.
- **Dashboard & Statistiques** : 100 % alimentés par PostgreSQL (aucune donnée fictive). Le taux de conformité exclut les observations indéterminées du dénominateur et affiche leur proportion séparément.
- **Laboratoire IA (Model Lab)** : inspection du modèle actif (classes, SHA-256, taille, périphérique), sélection et activation sécurisée des checkpoints locaux validés, tableau comparatif, benchmark à la demande, visualisation des courbes d’entraînement, matrices de confusion, métriques par classe, journaux et lancement/annulation d’entraînements locaux.
- **Règles de sécurité** : profils prédéfinis (`Construction`, `Mining`, `Warehouse`, `Manufacturing`) + **profils personnalisés (CRUD)**, sévérités par EPI, seuil de confiance, confirmation et cooldown.
- **Interface bilingue & multi-thèmes** : Français / Anglais (`FR` / `EN`) et thèmes **Clair / Sombre / Système** persistés localement.

---

## 2. Architecture du monorepo

Voir aussi [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) pour le guide collaborateur complet et le flux de données détaillé.

```text
safeworkia/
├── .github/                    # CI GitHub Actions + templates Issues & Pull Requests
├── .ia/                        # Spécifications, audit, décisions, tâches et journal vérifié
├── ai/                         # Moteur IA & Computer Vision (autonome)
│   ├── configs/                # training.yaml, inference.yaml, compliance.yaml
│   ├── datasets/               # prepare.py, explore.py, active_learning.py (export YOLO ZIP)
│   ├── inference/              # detector.py (YOLO26 + ByteTrack + floutage RGPD + annotations)
│   ├── notebooks/              # Notebooks Jupyter d’analyse, entraînement et évaluation
│   ├── rules/                  # compliance.py (EPI, seuils/classe, ROI, forklift), temporal_filter.py
│   └── training/               # train.py, evaluate.py, publish.py, benchmark.py, export.py, runtime.py
├── backend/                    # API FastAPI modulaire + Worker + PostgreSQL / Alembic
│   ├── app/
│   │   ├── main.py             # Point d’entrée FastAPI (lifespan, middleware, montage routers)
│   │   ├── config.py           # Constantes, profils prédéfinis, accesseurs dynamiques
│   │   ├── schemas.py          # Schémas Pydantic v2 & validation flux RTSP/IP
│   │   ├── database.py         # Modèles SQLAlchemy 2 (analyses, incidents, notifications, profiles, jobs)
│   │   ├── worker.py           # Exécution asynchrone, caméra bornée USB/RTSP, FFmpeg H.264, training
│   │   └── routers/            # Routes découpées par domaine (system, rules, models, analysis, incidents)
│   └── migrations/             # Migrations Alembic versionnées (0001, 0002)
├── frontend/                   # Application web React 19 + TypeScript strict + Vite
│   ├── public/shield.svg       # Logo SVG SafeWork AI
│   └── src/
│       ├── api.ts, types.ts    # Client API typé, helpers de formatage et audio
│       ├── components/         # Charts.tsx (SVG), Common.tsx (badges, comparateur avant/après)
│       ├── pages/              # 10 pages (Overview, Live, Video, Image/Batch, History, Incidents, Analytics, ModelLab, Rules, Settings)
│       ├── main.tsx            # Shell applicatif, sidebar, centre de notifications, toasts, routeur
│       └── style.css           # Design system émeraude/ardoise (clair/sombre/système)
├── docs/                       # ARCHITECTURE.md (guide technique collaborateur)
├── scripts/                    # services.py (make dev/stop), retention.py, verify_media.py
├── tests/                      # test_compliance.py, test_dataset.py, test_api.py
├── docker-compose.yml          # PostgreSQL 16 (port local 55434)
├── pyproject.toml              # Configuration centralisée Pytest & Ruff
├── .editorconfig               # Conventions multi-éditeurs
├── Makefile                    # Commandes unifiées (`make help`, `make check`, `make dev`)
├── requirements.txt            # Dépendances Python
├── .env.example                # Exemple de configuration locale
├── LICENSE                     # Licence MIT
├── SECURITY.md                 # Modèle de sécurité local-first & divulgation responsable
├── CODE_OF_CONDUCT.md          # Code de conduite collaborateurs
├── CONTRIBUTING.md             # Guide de contribution
└── README.md                   # Ce document
```

> **Note d’architecture Apple Silicon** : le moteur IA et le backend FastAPI s’exécutent **nativement sur macOS** pour exploiter directement le GPU Apple via PyTorch **MPS**. Seul PostgreSQL 16 tourne dans Docker Compose (un conteneur Linux Docker ne peut pas accéder nativement à Metal/MPS).

---

## 3. Prérequis

| Outil | Version recommandée | Rôle |
| --- | --- | --- |
| **Python** | `3.12` (ou `3.11`) | Moteur IA, entraînement YOLO26 et backend FastAPI |
| **Node.js & npm** | Node `20+` | Frontend React + TypeScript + Vite |
| **Docker & Docker Compose** | Récent | Instance locale PostgreSQL 16 |
| **FFmpeg** | Récent (`libx264`) | Réencodage vidéo MP4 H.264 et détection caméras macOS |
| **Git** | Récent | Gestion de version |

Espace disque conseillé : **~4 Go** disponibles (environnement virtuel PyTorch/Ultralytics, dataset Construction-PPE et checkpoints).

---

## 4. Installation (macOS, Linux, Windows)

### Sur macOS (Apple Silicon M1/M2/M3/M4/M5 — recommandé)

```sh
# 1. Cloner le dépôt
git clone https://github.com/Salif50/safework-ai.git
cd safework-ai

# 2. Installer FFmpeg si absent (via Homebrew)
brew install ffmpeg python@3.12

# 3. Créer l’environnement virtuel Python 3.12 + installer les dépendances Python et Frontend
make setup

# 4. Vérifier la plateforme, PyTorch et la disponibilité de MPS
make doctor
```

### Sur Linux (CPU ou GPU NVIDIA CUDA)

```sh
git clone https://github.com/Salif50/safework-ai.git
cd safework-ai

# Installer FFmpeg et Python 3.12 via votre gestionnaire de paquets (ex. apt)
sudo apt-get update && sudo apt-get install -y python3.12 python3.12-venv ffmpeg

make setup
make doctor
```

Sur une machine équipée d’un GPU NVIDIA compatible CUDA, `select_device("auto")` sélectionne automatiquement le GPU CUDA (`0`), sinon le CPU (`cpu`).

### Sur Windows (PowerShell / WSL2)

L’usage sous **WSL2 (Ubuntu)** est recommandé pour bénéficier du `Makefile` complet. Sous PowerShell natif :

```powershell
git clone https://github.com/Salif50/safework-ai.git
cd safework-ai
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
npm --prefix frontend ci
docker compose up -d --wait postgres
.\.venv\Scripts\python -m alembic upgrade head
```

---

## 5. Configuration de PostgreSQL et des variables d’environnement

Un fichier d’exemple `.env.example` est fourni à la racine :

```env
DATABASE_URL=postgresql+psycopg://safework:safework@127.0.0.1:55434/safework
SAFEWORK_WEIGHTS=storage/models/best.pt
SAFEWORK_STORAGE=storage/sessions
SAFEWORK_DEVICE=auto
SAFEWORK_MAX_UPLOAD_BYTES=268435456
SAFEWORK_RETENTION_DAYS=30
```

Démarrez PostgreSQL 16 dans Docker puis appliquez les migrations Alembic (`0001` et `0002`) :

```sh
make db-up
make migrate
```

PostgreSQL écoute uniquement sur la boucle locale `127.0.0.1:55434` (base `safework`, utilisateur `safework`).

---

## 6. Téléchargement et préparation du dataset (Construction-PPE)

L’archive volumineuse du dataset **n’est volontairement pas incluse dans le dépôt Git** afin de garder le dépôt léger et propre.

### 1. Télécharger le dataset officiel Construction-PPE

Téléchargez l’archive officielle Ultralytics (**Construction-PPE**, licence CC BY 4.0) et placez-la dans `datasets/construction-ppe.zip` :

- **Lien direct officiel (permanent)** : [`construction-ppe.zip` (Ultralytics Assets Release)](https://github.com/ultralytics/assets/releases/download/v0.0.0/construction-ppe.zip)
- **Page de documentation officielle** : [Ultralytics Construction-PPE Dataset](https://docs.ultralytics.com/datasets/detect/construction-ppe/)

Ou directement depuis votre terminal :

```sh
mkdir -p datasets
curl -L -o datasets/construction-ppe.zip \
  https://github.com/ultralytics/assets/releases/download/v0.0.0/construction-ppe.zip
```

### 2. Inspecter, préparer et explorer le dataset

```sh
# Vérifier l’archive sans extraction définitive
make dataset-check

# Extraire en préservant le ZIP d’origine, valider les 1 000 JPEG + 14 863 boîtes
# et générer le split reproductible (train / val officielle / test interne réservé)
make dataset-prepare

# Générer les figures exploratoires (distribution des classes, dimensions, aires, exemples)
make dataset-explore
```

La préparation génère `resources/datasets/construction-ppe/dataset.yaml` ainsi qu’un rapport d’audit JSON (`resources/datasets/construction-ppe/audit.json`) et les graphiques dans `experiments/dataset-audit/`.

---

## 7. Entraînement, évaluation et publication du modèle YOLO26

### 1. Télécharger les poids préentraînés officiels `yolo26n.pt`

```sh
make weights
```

### 2. Exécuter le smoke test puis l’entraînement complet

```sh
# Validation rapide du pipeline (1 epoch, 5% du train)
make train-smoke

# Entraînement complet (100 epochs, imgsz=640, batch=8, patience=20, seed=42)
make train
```

Si vous souhaitez forcer le CPU en cas d’incompatibilité matérielle :

```sh
make train DEVICE=cpu
```

Pour reprendre un entraînement interrompu depuis le dernier checkpoint :

```sh
make resume-training CHECKPOINT=experiments/<NOM_EXPERIENCE>/weights/last.pt
```

### 3. Évaluer sur le jeu de test réservé, publier et benchmarker

```sh
# Évaluation indépendante sur le split de test réservé (120 images)
.venv/bin/python -m ai.training.evaluate \
  experiments/<NOM_EXPERIENCE>/weights/best.pt \
  --output experiments/<NOM_EXPERIENCE>/test-evaluation

# Publier le checkpoint évalué vers storage/models/best.pt + manifeste SHA-256
make publish-model EXPERIMENT=experiments/<NOM_EXPERIENCE>

# Mesurer la latence réelle et les FPS sur une image locale
make benchmark \
  CHECKPOINT=storage/models/best.pt \
  IMAGE=resources/datasets/construction-ppe/construction-ppe/images/val/<IMAGE>.jpg
```

Exportation optionnelle vers ONNX ou Core ML :

```sh
.venv/bin/python -m ai.training.export storage/models/best.pt --format onnx --imgsz 640
```

---

## 8. Résultats réellement mesurés

Les métriques ci-dessous ont été obtenues lors de l’entraînement réel de **YOLO26n** (`experiments/20261210T205043.663014Z`) sur **Apple Silicon M5 (PyTorch 2.14.1 MPS)** pendant 100 epochs (0,975 h) sur la répartition préparée (678 train / 200 validation officielle / 120 test interne réservé).

### Métriques globales

| Partition | Images | Precision | Recall | F1 (agrégé) | mAP@50 | mAP@50–95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Validation officielle | 200 | `0.900` | `0.683` | `0.776` | `0.757` | `0.540` |
| **Test interne réservé** | **120** | **`0.878`** | **`0.740`** | **`0.803`** | **`0.792`** | **`0.592`** |

### Détail par classe (jeu de test interne réservé)

| Classe | Precision | Recall | F1 | mAP@50 | mAP@50–95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `Person` | 0.954 | 0.959 | 0.956 | 0.977 | 0.859 |
| `vest` | 0.954 | 0.877 | 0.914 | 0.922 | 0.769 |
| `forklift` | 0.905 | 0.889 | 0.897 | 0.920 | 0.630 |
| `helmet` | 0.940 | 0.819 | 0.876 | 0.914 | 0.714 |
| `goggles` | 0.965 | 0.887 | 0.924 | 0.914 | 0.609 |
| `gloves` | 0.911 | 0.761 | 0.829 | 0.846 | 0.676 |
| `boots` | 0.892 | 0.760 | 0.821 | 0.818 | 0.663 |
| `no_boots` | 0.839 | 0.705 | 0.766 | 0.771 | 0.625 |
| `no_vest` | 0.844 | 0.780 | 0.811 | 0.760 | 0.617 |
| `no_helmet` | 0.849 | 0.632 | 0.725 | 0.708 | 0.433 |
| `no_gloves` | 0.875 | 0.618 | 0.725 | 0.692 | 0.438 |
| `no_goggle` | 0.612 | 0.195 | 0.296 | 0.262 | 0.076 |

### Performances d’inférence mesurées (`imgsz=640`, pipeline complet)

Mesurées sur une photo réelle Construction-PPE (`Detector.predict` incluant prétraitement + inférence YOLO + association de conformité, hors capture caméra et encodage H.264) :

- **Apple M5 MPS (30 itérations)** : médiane **`20.15 ms`** · P95 `22.52 ms` · moyenne **`48.65 FPS`** (inférence brute batch test : `7.04 ms/image`).
- **Apple Silicon CPU (15 itérations)** : médiane **`20.08 ms`** · P95 `20.45 ms` · moyenne **`49.64 FPS`**.

---

## 9. Démarrage de l’application (Backend & Frontend)

### Option 1 : Démarrage tout-en-un

Démarre PostgreSQL, applique les migrations, lance le backend FastAPI (`127.0.0.1:8765`) et le frontend Vite (`127.0.0.1:5173`) :

```sh
make dev
```

Pour tout arrêter proprement :

```sh
make stop
```

### Option 2 : Deux terminaux séparés

```sh
# Terminal 1 : Base de données + Backend
make db-up
make migrate
make backend
# API disponible sur http://127.0.0.1:8765 (OpenAPI : http://127.0.0.1:8765/docs)

# Terminal 2 : Frontend
make frontend
# Interface disponible sur http://127.0.0.1:5173
```

Pour utiliser un checkpoint spécifique au démarrage :

```sh
SAFEWORK_WEIGHTS=experiments/<NOM>/weights/best.pt make backend
```

---

## 10. Guide d’utilisation (Caméra, Image, Vidéo, Laboratoire IA)

- **Caméra en direct (`/live`)** :
  1. Sur macOS, accordez l’autorisation **Appareil photo** au terminal ou à l’IDE exécutant le backend dans *Réglages Système → Confidentialité et sécurité → Appareil photo*.
  2. Choisissez votre caméra, réglez si besoin les paramètres d’inférence (`seuil`, `résolution`, `saut de frames`) et les options d’annotation, puis cliquez sur **Démarrer**.
  3. Utilisez **Capture** pour télécharger une image annotée, ou cochez **Enregistrer** pour générer un MP4 H.264 à l’arrêt.
- **Analyse d’image (`/images`)** : déposez une photo (`JPG`, `PNG`, `WEBP`), lancez l’analyse, basculez entre la vue côte à côte et le **comparateur avant/après**, utilisez le **zoom** et exportez en JPG, PDF, JSON ou CSV.
- **Analyse vidéo (`/videos`)** : déposez une vidéo (`MP4`, `MOV`, `AVI`, `MKV`), suivez la progression réelle et l’ETA, cliquez sur les incidents horodatés pour positionner directement la vidéo annotée au bon instant, ou téléchargez le MP4 H.264 et les rapports.
- **Laboratoire IA (`/models`)** : inspectez le modèle actif, activez un autre checkpoint local validé, comparez les expériences, lancez un benchmark ou un entraînement local (smoke ou complet).

---

## 11. API REST & WebSocket

Toutes les routes sont versionnées sous `/api/v1` (documentation interactive OpenAPI sur `http://127.0.0.1:8765/docs`) :

| Domaine | Endpoints principaux |
| --- | --- |
| **Système & Caméras** | `GET /health`, `GET /system/info`, `GET /system/devices`, `GET /cameras` |
| **Modèles & Expériences** | `GET /models`, `GET /models/active`, `GET /models/{id}`, `POST /models/{id}/activate`, `POST /models/{id}/benchmark`, `GET /models/experiments`, `GET /models/experiments/{name}/artifacts/{path}`, `GET /models/experiments/{name}/logs` |
| **Entraînement** | `POST /training/jobs`, `GET /training/jobs`, `GET /training/jobs/{id}`, `POST /training/jobs/{id}/cancel`, `GET /training/jobs/{id}/metrics` |
| **Analyses** | `POST /live/sessions`, `POST /live/sessions/{id}/stop`, `POST /live/sessions/{id}/snapshot`, `GET /live/sessions/{id}/stream`, `POST /analysis/images`, `POST /analysis/videos`, `POST /analysis/videos/{id}/cancel`, `GET /sessions/{id}` |
| **Incidents & Notifications** | `GET/PATCH/DELETE /incidents/{id}`, `GET /incidents/{id}/snapshot`, `GET /notifications`, `PATCH /notifications/{id}/read`, `POST /notifications/read-all` |
| **Règles & Profils** | `GET/PATCH /safety-rules`, `GET/POST /safety-rules/profiles`, `PATCH/DELETE /safety-rules/profiles/{id}` |
| **Statistiques & Rapports** | `GET /analytics/overview`, `GET /analytics/incidents`, `GET /analytics/compliance`, `GET /analytics/sessions`, `GET /reports/sessions/{id}?format=pdf\|csv\|json`, `GET /reports/incidents?format=csv\|pdf\|json` |
| **WebSocket** | `WS /api/v1/ws/{session_id}` (`SESSION_STARTED`, `DETECTION_RESULT`, `ANALYSIS_PROGRESS`, `INCIDENT_CREATED`, `INCIDENT_RESOLVED`, `ANALYSIS_COMPLETED`, `SESSION_STOPPED`, `ERROR`, `HEARTBEAT`) |

---

## 12. Tests, qualité et rétention des médias

```sh
# Tests unitaires (18 scénarios de conformité + dataset) et tests d’intégration API
make test

# Vérification statique et formatage Python (Ruff)
make lint
make format

# Vérification TypeScript strict + build de production Vite
npm --prefix frontend run build
```

Les tests synthétiques (`tests/test_compliance.py`) valident le moteur de règles déterministe et sont explicitement distingués des vérifications sur médias réels (`scripts/verify_media.py`).

### Politique de rétention locale des médias

```sh
# Lister les médias éligibles à la suppression (30 jours par défaut, via SAFEWORK_RETENTION_DAYS)
.venv/bin/python -m scripts.retention

# Appliquer la suppression des médias expirés (préserve le dataset et les métadonnées PostgreSQL)
.venv/bin/python -m scripts.retention --apply
```

---

## 13. Sécurité et confidentialité

- Exposition réseau limitée à `127.0.0.1` / `localhost` par défaut (`TrustedHostMiddleware` + vérification de l’origine locale sur les requêtes mutantes et WebSocket).
- Validation stricte des fichiers importés (extension, taille maximale configurable, décodage réel Pillow/OpenCV, limite de résolution 24 Mpx).
- Protection contre les *path traversal*, liens symboliques et archives malveillantes.
- Chargement des poids strictement limité aux checkpoints locaux approuvés (`storage/models/` vérifié par **SHA-256** et `experiments/` vérifié par intégrité d’archive).
- Aucune commande shell construite à partir d’entrées utilisateur ; invocations FFmpeg uniquement par liste d’arguments.
- **Zéro reconnaissance faciale** et **zéro envoi d’images vers le cloud**.

---

## 14. Résolution des problèmes

- **« Modèle EPI indisponible » (HTTP 503)** : vérifiez que `storage/models/best.pt` existe (après `make train` + `make publish-model`) ou définissez `SAFEWORK_WEIGHTS` vers un checkpoint entraîné valide.
- **« PostgreSQL indisponible » (HTTP 503)** : lancez Docker Desktop puis exécutez `make db-up && make migrate`.
- **La caméra ne s’ouvre pas sur macOS** : autorisez l’accès caméra à l’application qui lance le backend dans *Réglages Système → Confidentialité et sécurité → Appareil photo*, et assurez-vous qu’aucune autre session caméra n’est déjà active.
- **Port déjà utilisé (`8765` ou `5173`)** : exécutez `make stop` ou arrêtez le processus précédent avant de relancer `make dev`.
- **Incompatibilité MPS sur une opération PyTorch** : forcez le repli CPU via `SAFEWORK_DEVICE=cpu make backend` ou `make train DEVICE=cpu`.

---

## 15. Licences, limites et roadmap

### Licences
- **Code source SafeWork AI** : distribué sous licence **[MIT](LICENSE)**.
- **Dataset Construction-PPE** : fourni par Ultralytics sous licence **CC BY 4.0** (voir les conditions incluses dans l’archive et la [page Construction-PPE](https://docs.ultralytics.com/datasets/detect/construction-ppe/)).
- **Ultralytics YOLO** : consultez la [licence Ultralytics](https://www.ultralytics.com/license) (AGPL-3.0 / licence commerciale) avant toute redistribution ou exploitation commerciale.

### Limites connues
- SafeWork AI constitue une **aide à la décision** et ne remplace pas un dispositif de sécurité certifié ni la supervision humaine.
- Les taux de fausses alertes et de violations manquées au niveau incident nécessitent des séquences vidéo de terrain annotées (absentes de l’archive statique Construction-PPE).
- La classe `no_goggle` reste la plus difficile (`mAP@50 = 0.262`) en raison de la petite taille des lunettes dans le champ de vision.

### Roadmap
- Comparaison systématique **YOLO26n vs YOLO26s vs YOLO26m** dans le Laboratoire IA.
- Évaluation sur des séquences vidéo multi-caméras de terrain annotées (mesure des taux réels de fausses alertes et violations manquées).
- Benchmark et déploiement optimisé **Core ML / ONNX Runtime** sur Apple Silicon.
- Support optionnel des flux RTSP multi-caméras avec authentification et contrôle d’accès pour les déploiements sur réseau privé.
