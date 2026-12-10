# Architecture & Guide Collaborateur — SafeWork AI

Ce document présente l’organisation modulaire du dépôt **SafeWork AI** afin de faciliter l’intégration de nouveaux contributeurs et limiter les conflits de fusion (merge conflicts).

---

## 1. Vue d’ensemble des dossiers

```text
safeworkia/
├── ai/                         # Moteur IA 100 % local (indépendant du web)
│   ├── configs/                # Hyperparamètres YAML (training, inference, compliance)
│   ├── datasets/               # Préparation, audit, exploration & export Active Learning YOLO
│   ├── inference/              # Détecteur YOLO26, ByteTrack, floutage RGPD & annotation OpenCV
│   ├── notebooks/              # Notebooks reproductibles d’analyse, entraînement et évaluation
│   ├── rules/                  # Association EPI/personne, seuils par classe, ROI, forklift, filtre temporel
│   └── training/               # Entraînement, évaluation, benchmark, export ONNX/CoreML, publication SHA-256
│
├── backend/                    # API FastAPI + Worker local + PostgreSQL 16
│   ├── app/
│   │   ├── main.py             # Point d’entrée FastAPI (~100 lignes : lifespan, sécurité, montage routers)
│   │   ├── config.py           # Constantes, profils prédéfinis, accesseurs dynamiques (storage/DB)
│   │   ├── schemas.py          # Schémas Pydantic v2 & validation URL RTSP/IP
│   │   ├── database.py         # Modèles SQLAlchemy 2 (analyses, incidents, settings, notifications, profiles, training)
│   │   ├── worker.py           # Exécution média, file caméra bornée (USB/RTSP), persistance incidents & training
│   │   └── routers/            # Endpoints découpés par domaine métier
│   │       ├── system.py       # /health, /system/*, /cameras, /notifications/*
│   │       ├── rules.py        # /safety-rules/* & profils personnalisés
│   │       ├── models.py       # /models/*, /training/*, /active-learning/*
│   │       ├── analysis.py     # /analysis/*, /live/*, /sessions/*, /ws/{id}
│   │       └── incidents.py    # /incidents/*, /analytics/*, /reports/* (PDF/CSV/JSON)
│   └── migrations/             # Migrations Alembic versionnées (0001, 0002, ...)
│
├── frontend/                   # Interface React 19 + TypeScript strict + Vite
│   └── src/
│       ├── main.tsx            # Routeur, barre latérale, centre de notifications, toasts
│       ├── api.ts              # Client fetch typé, helpers formatage & alertes audio WebAudio
│       ├── types.ts            # Contrats TypeScript partagés
│       ├── style.css           # Design system clair/sombre/système responsive
│       ├── components/         # Charts.tsx (SVG natifs), Common.tsx (badges, avant/après)
│       └── pages/              # 10 pages métier autonomes (Overview, Live, Video, Image, History, Incidents, Analytics, ModelLab, SafetyRules, Settings)
│
├── tests/                      # Tests unitaires IA/dataset + intégration API isolée (SQLite temp)
├── scripts/                    # Orchestration locale (services.py), rétention, vérification e2e
├── docs/                       # Documentation technique et architecture
├── .github/                    # CI GitHub Actions + templates Issues & Pull Requests
├── pyproject.toml              # Configuration centralisée Pytest & Ruff
├── .editorconfig               # Conventions d’indentation et fins de ligne multi-éditeurs
└── Makefile                    # Commandes unifiées (`make help`, `make check`, `make dev`, ...)
```

---

## 2. Flux de données de bout en bout

```text
[Image / Lot / Vidéo / Webcam / RTSP]
                │
                ▼
  backend/app/routers/analysis.py   ──► Validation format/taille/URL + création session DB
                │
                ▼
     backend/app/worker.py          ──► File bornée caméra / décodage OpenCV
                │
                ▼
   ai/inference/detector.py         ──► YOLO26 (MPS/CUDA/CPU) + ByteTrack (vidéo/live)
                │
                ▼
    ai/rules/compliance.py          ──► Association EPI, seuils par classe, ROI & proximité chariot
    ai/rules/temporal_filter.py     ──► Confirmation temporelle & déduplication (vidéo/live)
                │
                ▼
  PostgreSQL 16 + storage/sessions/ ──► Incidents + Captures JPEG (floutées si RGPD) + Notifications
                │
                ▼
     WebSocket / REST API v1        ──► Tableau de bord, Historique, Rapports PDF/CSV/JSON, Active Learning ZIP
```

---

## 3. Où ajouter une nouvelle fonctionnalité ?

| Besoin | Fichiers à modifier / créer |
|---|---|
| Nouvelle règle EPI ou danger spatial | `ai/rules/compliance.py`, `tests/test_compliance.py` |
| Nouvel endpoint REST | Ajouter dans le routeur métier adapté sous `backend/app/routers/` + schéma dans `schemas.py` + test dans `tests/test_api.py` |
| Nouvelle table ou colonne DB | `backend/app/database.py` + nouvelle migration Alembic dans `backend/migrations/versions/` |
| Nouvelle page UI | Créer `frontend/src/pages/<MaPage>.tsx`, ajouter les types dans `types.ts`, enregistrer la route dans `main.tsx` |
| Vérification complète avant PR | Exécuter `make check` (`ruff check` + `pytest` + `tsc --noEmit && vite build`) |
