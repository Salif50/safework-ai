# Documentation Technique Complète — SafeWork AI

> Ce document décrit l’**architecture technique**, la **stack technologique**, les **algorithmes internes** et le **processus complet de mise en place de bout en bout** (de l’audit du dataset jusqu’à la CI/CD) de la plateforme **SafeWork AI**.
> Pour une prise en main rapide et pédagogique (grand public / débutant), consultez [README.md](README.md).

---

## Table des matières

1. [Principes d’ingénierie et contraintes d’architecture](#1-principes-dingénierie-et-contraintes-darchitecture)
2. [Stack technologique et justifications](#2-stack-technologique-et-justifications)
3. [Architecture détaillée du système](#3-architecture-détaillée-du-système)
   - [3.1 Flux de données de bout en bout](#31-flux-de-données-de-bout-en-bout)
   - [3.2 Moteur IA & Vision par ordinateur (`ai/`)](#32-moteur-ia--vision-par-ordinateur-ai)
   - [3.3 Backend modulaire FastAPI & Worker (`backend/`)](#33-backend-modulaire-fastapi--worker-backend)
   - [3.4 Modèle de données PostgreSQL 16 & Alembic](#34-modèle-de-données-postgresql-16--alembic)
   - [3.5 Frontend modulaire React 19 & TypeScript (`frontend/`)](#35-frontend-modulaire-react-19--typescript-frontend)
4. [Processus de mise en place du début jusqu’à la fin](#4-processus-de-mise-en-place-du-début-jusquà-la-fin)
   - [Phase 1 — Audit et préparation scientifique du dataset](#phase-1--audit-et-préparation-scientifique-du-dataset)
   - [Phase 2 — Entraînement, évaluation, benchmark et publication SHA-256](#phase-2--entraînement-évaluation-benchmark-et-publication-sha-256)
   - [Phase 3 — Moteur de règles HSE, suivi temporel, dangers spatiaux et rendu bilingue](#phase-3--moteur-de-règles-hse-suivi-temporel-dangers-spatiaux-et-rendu-bilingue)
   - [Phase 4 — Backend modulaire FastAPI, streaming vidéo/RTSP, PDF et Active Learning](#phase-4--backend-modulaire-fastapi-streaming-vidéortsp-pdf-et-active-learning)
   - [Phase 5 — Interface React 19, Briefing HSE dynamique et synthèse vocale](#phase-5--interface-react-19-briefing-hse-dynamique-et-synthèse-vocale)
   - [Phase 6 — Assurance qualité, sécurité local-first, tests et CI GitHub Actions](#phase-6--assurance-qualité-sécurité-local-first-tests-et-ci-github-actions)
5. [Modèle de sécurité et confidentialité RGPD](#5-modèle-de-sécurité-et-confidentialité-rgpd)
6. [Métriques de performance, validation et limites techniques](#6-métriques-de-performance-validation-et-limites-techniques)

---

## 1. Principes d’ingénierie et contraintes d’architecture

SafeWork AI a été conçu selon cinq principes architecturaux stricts :

1. **Exécution 100 % locale (Local-First & Zero Cloud)** : l’inférence Deep Learning, le suivi multi-objets, l’encodage vidéo, la base de données et la synthèse vocale fonctionnent intégralement en local. Aucun flux vidéo ni donnée biométrique ne quitte la machine.
2. **Exploitation native du GPU Apple Silicon (MPS)** : sur macOS, les conteneurs Docker Linux ne peuvent pas accéder au framework Metal/MPS. Par conséquent, **seul PostgreSQL 16 est conteneurisé via Docker Compose**, tandis que le moteur PyTorch/YOLO26 et le serveur FastAPI s’exécutent nativement dans un environnement virtuel Python 3.12 (`auto` → `mps` → `cuda` → `cpu`).
3. **Découplage strict IA / Backend / Frontend** : le package `ai/` ne dépend ni de FastAPI, ni de SQLAlchemy, ni du web. Il peut être exécuté, testé et entraîné en toute autonomie.
4. **Séparation entre détection probabiliste et règles HSE déterministes** : le modèle YOLO ne décide pas seul d’une infraction ; ses sorties brutes sont filtrées par un moteur déterministe testable (`ai/rules/compliance.py` et `ai/rules/temporal_filter.py`) distinguant rigoureusement `PRESENT`, `ABSENT`, `NOT_VISIBLE` et `UNCERTAIN`.
5. **Reproductibilité et intégrité cryptographique** : les données d’origine (`datasets/construction-ppe.zip`) ne sont jamais modifiées ; les splits sont figés par graine aléatoire (`seed=42`) et les checkpoints publiés sont contrôlés par empreinte **SHA-256** (`storage/models/evaluated.json`).

---

## 2. Stack technologique et justifications

### Couche IA & Computer Vision (`ai/`)

| Technologie | Version | Rôle technique | Justification |
| --- | --- | --- | --- |
| **Python** | `3.12` | Runtime principal IA & Backend | Typage moderne (`StrEnum`, unions `\|`), performance et compatibilité PyTorch/Ultralytics |
| **Ultralytics YOLO26n** | `ultralytics==8.4.233` | Détection d’objets 12 classes + ByteTrack | Architecture légère (2,39 M paramètres, 5,4 GFLOPs, 5,45 Mo) offrant ~48–50 FPS en local |
| **PyTorch** | `2.14+` / `2.15` | Backend de calcul tenseur (`MPS`, `CUDA`, `CPU`) | Accélération native Apple Silicon Metal (MPS) et repli CPU transparent |
| **OpenCV (`cv2`)** | Bundlé Ultralytics | Décodage image/vidéo, capture webcam/RTSP, floutage gaussien | Pipeline bas niveau haute performance en BGR NumPy |
| **Pillow (`PIL`)** | `>=13,<14` | Validation sécurisée des uploads & rendu typographique UTF-8 | Permet le rendu TrueType anti-aliasé avec accents français (`é`, `è`, `à`, `ç`) sur les frames annotées |
| **LAP (`lap`)** | `>=0.5.12,<1` | Assignation linéaire hongroise pour ByteTrack | Association rapide et stable des identifiants `track_id` entre frames |
| **PyYAML** | `6.0.4` | Configuration déclarative des hyperparamètres (`ai/configs/*.yaml`) | Reproductibilité des entraînements et paramètres d’inférence |

### Couche Backend & Persistance (`backend/`)

| Technologie | Version | Rôle technique | Justification |
| --- | --- | --- | --- |
| **FastAPI** | `>=0.115,<1` | API REST `/api/v1` + WebSocket + Streaming MJPEG | Validation Pydantic v2 native, OpenAPI automatique, support asynchrone WS/SSE |
| **Uvicorn** | `>=0.34,<1` | Serveur ASGI (`--reload` en développement) | Léger, rapide, support WebSockets (`websockets>=13,<17`) |
| **SQLAlchemy 2** | `>=2,<3` | ORM typé (`Mapped[...]`) & transactions ACID | Requêtes paramétrées sûres, compatible PostgreSQL 16 en prod et SQLite en tests isolés |
| **psycopg 3** | `>=3.2,<4` | Driver binaire PostgreSQL natif | Performances et gestion native JSON/UUID/DateTime timezone-aware |
| **PostgreSQL** | `16-alpine` (Docker) | Persistance relationnelle + JSONB/JSON structuré | Fiabilité ACID, indexation sur statuts/timestamps, volume persistant local |
| **Alembic** | `>=1.14,<2` | Migrations de schéma versionnées (`0001`, `0002`) | Évolution contrôlée et réversible de la base sans perte de données |
| **ReportLab** | `>=4,<5` | Génération de rapports PDF vectoriels bilingues | Génération 100 % Python sans dépendance navigateur headless, intégration d’images JPEG |
| **FFmpeg (`libx264`)** | Système | Encodage vidéo streaming `yuv420p` + `+faststart` | Compatibilité universelle HTML5 `<video>` (Safari, Chrome, Firefox) sans saturer la RAM |

### Couche Frontend (`frontend/`)

| Technologie | Version | Rôle technique | Justification |
| --- | --- | --- | --- |
| **React** | `19.0.0` | Interface SPA réactive | Composants déclaratifs modernes et écosystème mature |
| **TypeScript** | `5.9.0` (strict) | Typage statique bout en bout (`types.ts`) | Détection des régressions d’API dès la compilation (`tsc --noEmit`) |
| **Vite** | `7.0.0` | Serveur de dev HMR + proxy `/api` & `/ws` + bundler Rollup | Démarrage instantané et bundle de production optimisé (~125 Ko gzip) |
| **TanStack React Query** | `^5.0.0` | Gestion du cache serveur, polling adaptatif et invalidations | Synchronisation temps réel propre entre analyses, incidents, notifications et stats |
| **React Router** | `^7.0.0` | Routage client des 10 pages métier | Navigation fluide sans rechargement complet |
| **Lucide React** | `^0.575.0` | Bibliothèque d’icônes SVG légères | Cohérence visuelle et tree-shaking natif |
| **Web Audio & Web Speech API** | Navigateur natif | Bips d’alerte & annonces vocales bilingues (`fr-FR` / `en-US`) | Fonctionnement 100 % hors ligne, zéro service TTS externe |

### Qualité, Outillage & CI/CD

| Outil | Version / Config | Rôle |
| --- | --- | --- |
| **Pytest** | `9.2.0` (`pyproject.toml`) | 38 tests unitaires (règles, dataset, annotations) et d’intégration API (serveur HTTP/WS réel + SQLite isolé) |
| **Ruff** | `0.17.7` (`pyproject.toml`) | Linting et formatage Python ultra-rapide (`E`, `F`, `I`, `B`, `UP`, `W`) |
| **GitHub Actions** | `.github/workflows/ci.yml` | Pipeline CI à 2 jobs parallèles : `Python (Ruff + Pytest)` + `Frontend (TypeScript + Vite)` |
| **Makefile + `scripts/services.py`** | Multi-commandes | Orchestration unifiée (`make setup`, `make dev`, `make check`, `make train`, `make publish-model`) |

---

## 3. Architecture détaillée du système

### 3.1 Flux de données de bout en bout

```text
  Sources d’entrée :
  [Image / Lot ≤20]   [Vidéo MP4/MOV/AVI/MKV]   [Webcam USB]   [Caméra IP / RTSP]
          │                     │                     │                 │
          └─────────────────────┴──────────┬──────────┴─────────────────┘
                                           ▼
               ┌───────────────────────────────────────────────────────┐
               │  backend/app/routers/analysis.py                      │
               │  • Validation MIME/taille/PIL verify/URL RTSP         │
               │  • Création ligne `analyses` (status=RUNNING)         │
               │  • Soumission dans ThreadPoolExecutor(max_workers=1)  │
               └───────────────────────────┬───────────────────────────┘
                                           ▼
               ┌───────────────────────────────────────────────────────┐
               │  backend/app/worker.py :: process()                   │
               │  • Capture : cv2.imread | VideoCapture |              │
               │              BoundedCameraReader(maxsize=2, RTSP)     │
               │  • Frame skip optionnel & suivi FPS / progression/ETA │
               └───────────────────────────┬───────────────────────────┘
                                           ▼
               ┌───────────────────────────────────────────────────────┐
               │  ai/inference/detector.py :: Detector.predict()       │
               │  • YOLO26n (imgsz=800+TTA image | imgsz=640 live/vid) │
               │  • ByteTrack (assignation track_id sur classe person) │
               │  • ai/rules/compliance.py :: assess() + detect_hazards│
               │  • ai/rules/temporal_filter.py :: TemporalFilter      │
               └───────────────────────────┬───────────────────────────┘
                                           ▼
               ┌───────────────────────────────────────────────────────┐
               │  ai/inference/detector.py :: annotate()               │
               │  • Floutage RGPD optionnel (anonymize_faces)          │
               │  • Zones ROI + boîtes couleur par EPI + HUD bilingue  │
               │  • Rendu Pillow TrueType UTF-8 + anti-collision pills │
               └──────────┬───────────────────────────────┬────────────┘
                          ▼                               ▼
      ┌───────────────────────────────────┐   ┌─────────────────────────────────┐
      │  Persistance locale               │   │  Diffusion temps réel           │
      │  • PostgreSQL 16 : analyses,      │   │  • WebSocket /api/v1/ws/{id}    │
      │    incidents, notifications       │   │  • Flux MJPEG /live/.../stream  │
      │  • Disque storage/sessions/{id}/  │   │  • TanStack Query + Toasts      │
      │    result.jpg | result.mp4 (H264) │   │  • WebAudio + Web Speech FR/EN  │
      │    incidents/{inc_id}.jpg         │   │  • Briefing HSE & Exports PDF   │
      └───────────────────────────────────┘   └─────────────────────────────────┘
```

### 3.2 Moteur IA & Vision par ordinateur (`ai/`)

#### 1. `Detector` et `Tracker` (`ai/inference/detector.py`)
- **Chargement sécurisé** : le modèle est instancié via `YOLO(str(weights), task="detect")`, avec vérification que le checkpoint contient bien au minimum les classes essentielles (`person`, `helmet`, `vest`, `no_helmet`, `no_vest`). Les accès au modèle sont protégés par un verrou `threading.Lock()`.
- **Normalisation des libellés (`normalize`)** : les alias du dataset (`Person`, `no_goggle`, `hardhat`, `safety_vest`, etc.) sont normalisés vers un vocabulaire canonique (`person`, `helmet`, `vest`, `gloves`, `boots`, `goggles`, `no_*`, `forklift`).
- **Inférence adaptative** :
  - Sur **image statique**, `imgsz=800` + Test-Time Augmentation (`augment=True`) + `iou=0.55` maximisent le rappel sur les petits EPI.
  - Sur **vidéo / live / RTSP**, `augment=False` et `imgsz=640` maintiennent une cadence temps réel (~48–50 FPS), couplés à une instance dédiée de `BYTETracker` par session (réinitialisée proprement à chaque session pour éviter la fuite d’identifiants).
  - Le seuil brut passé à YOLO est calculé dynamiquement (`min(0.15, threshold, *class_thresholds.values())`) afin de ne jamais jeter prématurément des détections de petits objets avant l’étape de filtrage par classe.

#### 2. Moteur d’association anatomique & conformité (`ai/rules/compliance.py`)
- **5 EPI de base (`CORE_PPE`)** : `("helmet", "vest", "gloves", "boots", "goggles")`.
- **Seuils calibrés par classe (`DEFAULT_CLASS_THRESHOLDS`)** :
  - Objets moyens/grands : `person: 0.40`, `helmet/no_helmet: 0.40`, `vest/no_vest: 0.40`, `forklift: 0.40`.
  - Petits objets : `gloves: 0.30`, `no_gloves: 0.32`, `boots: 0.30`, `no_boots: 0.32`, `goggles: 0.28`, `no_goggles: 0.30`.
  - La fonction publique `threshold_for(label, default, class_thresholds)` est utilisée uniformément dans `assess()`, `detect_hazards()`, `annotate()` et le comptage `equipment_counts`.
- **Régions anatomiques relatives (`REGIONS`) et couverture minimale (`MIN_COVERAGE`)** :
  - Chaque boîte `person` définit 5 sous-boîtes relatives normalisées :
    - `helmet` : `(-0.04, -0.15, 1.04, 0.32)`, couverture min `0.55`
    - `goggles` : `(0.04, -0.04, 0.96, 0.34)`, couverture min `0.50`
    - `vest` : `(-0.04, 0.12, 1.04, 0.74)`, couverture min `0.55`
    - `gloves` : `(-0.22, 0.20, 1.22, 0.94)`, couverture min `0.42`
    - `boots` : `(-0.15, 0.66, 1.15, 1.16)`, couverture min `0.45`
  - Une détection EPI n’est associée à une personne que si sa fraction d’aire incluse dans la région correspondante atteint `MIN_COVERAGE`. Si deux travailleurs sont en compétition à moins de `0.15` d’écart, l’association est marquée `UNCERTAIN` (jamais attribuée arbitrairement).
  - Un casque tenu à la main (au niveau du torse) ou posé sur une table hors zone tête est rejeté et laisse le casque `NOT_VISIBLE`.
- **Double sortie `Assessment.equipment` vs `Assessment.observed`** :
  - `equipment` : évalue uniquement les EPI **requis** (règle globale + EPI additionnels d’une zone ROI occupée) et calcule `Compliance` (`NON_COMPLIANT` si au moins un `ABSENT`, `COMPLIANT` si tous `PRESENT`, sinon `UNKNOWN`).
  - `observed` : capture systématiquement les **5 EPI identifiés** sur la personne même s’ils ne sont pas obligatoires dans la règle courante, pour enrichir l’affichage couleur et le diagnostic.

#### 3. Filtrage temporel (`ai/rules/temporal_filter.py`)
- Appliqué sur les flux suivis (vidéo, webcam, RTSP) en se basant sur le **timestamp réel** du média (monotone strict).
- Pour chaque paire `(track_id, equipment)` :
  - Une absence détectée ouvre une `Observation(since, last)` et maintient la personne en état `PENDING` tant que `timestamp - since < confirmation_seconds`.
  - Les micro-scintillements (perte de détection d’une ou quelques frames) sont tolérés dans la limite de `max_gap_seconds` (1,0 s par défaut) sans réinitialiser le chronomètre.
  - Au franchissement de `confirmation_seconds`, une `Transition` unique (avec UUID) est émise : les frames suivantes sont dédupliquées.
  - Dès qu’une preuve positive (`PRESENT`) est observée, une `Transition(resolved=True)` clôt automatiquement l’incident.

#### 4. Dangers spatiaux & RGPD (`compliance.py`, `detector.py`)
- **Proximité chariot élévateur (`forklift_proximity`)** : distance bord-à-bord `edge_distance(person.box, forklift.box)` normalisée par `max(forklift.diagonal, person.diagonal)` ; alerte `CRITICAL` si le ratio `<= forklift_proximity_ratio` (défaut `0.35`).
- **Zones de danger polygonales (`zone_intrusion` & EPI renforcés)** : polygones normalisés `[0..1, 0..1]` évalués par **ray-casting** (`point_in_polygon`) sur les pieds et le centre de chaque travailleur.
- **Anonymisation RGPD (`anonymize_faces`)** : flou gaussien adaptatif (`cv2.GaussianBlur`, noyau impair proportionnel à la taille de la tête) appliqué sur la bande supérieure `[0..30 %]` en hauteur et `[16..84 %]` en largeur de chaque boîte `person`, **avant** écriture des images annotées, vidéos MP4 et captures d’incidents.

#### 5. Moteur d’annotations visuelles couleur & bilingues (`annotate`)
- Conversion temporaire vers Pillow (`ImageDraw` + police TrueType mise en cache via `@lru_cache`) pour un rendu net UTF-8 des caractères accentués français et anglais.
- Palette dédiée haute visibilité par EPI (Cyan casque, Vert gilet, Violet gants, Ambre chaussures, Turquoise lunettes, Orange chariot, Rouge absences/alertes) avec voile translucide (`alpha = 0.14`) et coins renforcés sur les travailleurs.
- **Algorithme d’évitement de collision (`_rects_overlap` + `placed_pills`)** : les étiquettes des travailleurs sont placées en premier puis chaque pastille EPI est décalée automatiquement si elle chevauche une pastille déjà dessinée.
- **Bandeau HUD bilingue** en haut de chaque frame affichant le verdict global et les compteurs colorés par EPI.

---

### 3.3 Backend modulaire FastAPI & Worker (`backend/`)

Après refactorisation, `backend/app/main.py` est réduit à ~103 lignes (bootstrap FastAPI, `lifespan`, middlewares de sécurité, montage des 5 routeurs) :

| Module | Responsabilité principale |
| --- | --- |
| `backend/app/main.py` | Initialisation FastAPI, restauration du modèle actif persisté, `TrustedHostMiddleware`, garde d’origine locale |
| `backend/app/config.py` | Constantes (`MAX_BYTES`, `TYPES`, `DEFAULT_RULES`, `BUILTIN_PROFILES`, `ALLOWED_ARTIFACTS`) et accesseurs dynamiques (`db_transaction`, `storage_dir`, `active_learning_dir`) |
| `backend/app/schemas.py` | Validation Pydantic v2 (`Rules`, `ZoneConfig`, `ProfilePayload`, `AnnotationOptions`, `Camera`, `TrainingRequest`, `IncidentUpdate`, `ActiveLearningExportRequest`) + `validate_stream_url()` |
| `backend/app/routers/system.py` | `/health`, `/system/info`, `/system/devices`, `/cameras`, `/notifications/*` |
| `backend/app/routers/rules.py` | `/safety-rules`, `/safety-rules/profiles` (CRUD profils personnalisés) |
| `backend/app/routers/models.py` | `/models/*`, activation SHA-256, benchmark, artefacts d’expériences, `/training/jobs/*`, `/active-learning/*` |
| `backend/app/routers/analysis.py` | `/analysis/images`, `/analysis/images/batch`, `/analysis/videos`, `/live/sessions`, `/sessions` (historique + suppression), `/ws/{id}` |
| `backend/app/routers/incidents.py` | `/incidents/*`, captures JPEG, `/analytics/*`, rapports bilingues PDF/CSV/JSON (`?lang=fr\|en`, `_session_verdict`) |
| `backend/app/worker.py` | Exécuteur asynchrone (`ThreadPoolExecutor(max_workers=1)`), `BoundedCameraReader`, encodage FFmpeg `libx264`, persistance incidents (`persist_events`, `persist_image_incidents`, `persist_hazard_alerts`), lanceur/annulation d’entraînements locaux |

#### Concurrence et streaming dans `worker.py`
- **Exclusion des tâches lourdes** : un seul worker vision (`max_workers=1`) protège le GPU/CPU local contre la saturation. Le mode lot d’images (`/analysis/images/batch`) utilise `allow_queue=True` pour enfiler jusqu’à 20 images séquentiellement dans la pool sans erreur `409`.
- **Capture caméra bornée (`BoundedCameraReader`)** : un thread dédié lit en continu la webcam ou le flux RTSP dans une `queue.Queue(maxsize=2)` en écartant la frame la plus ancienne si la file est pleine (latence bornée, jamais d’accumulation mémoire). En cas de coupure RTSP, jusqu’à 5 reconnexions avec backoff progressif sont tentées automatiquement.
- **Encodage H.264 en streaming (`video_writer`)** : les frames BGR annotées sont poussées directement vers `stdin` d’un sous-processus `ffmpeg` (`-c:v libx264 -pix_fmt yuv420p -movflags +faststart`, padding dimensions paires), sans jamais stocker la vidéo décodée en RAM.
- **Bus d’événements temps réel (`Job.events`)** : un ring buffer `deque(maxlen=128)` indexé par compteur monotone alimente la boucle WebSocket (`/api/v1/ws/{id}`) avec détection de reconnexion et heartbeat périodique.

---

### 3.4 Modèle de données PostgreSQL 16 & Alembic

Le schéma est géré par SQLAlchemy 2 (`backend/app/database.py`) et versionné via Alembic (`backend/migrations/versions/0001_*.py`, `0002_*.py`) :

| Table | Clé primaire & colonnes clés | Relations & index |
| --- | --- | --- |
| `analyses` | `id (UUID)`, `source`, `status`, `name`, `model`, `config (JSON)`, `result (JSON)`, `created_at` | Index sur `status`, `created_at` |
| `incidents` | `id (UUID)`, `analysis_id (FK)`, `equipment`, `status`, `comment`, `evidence (JSON)`, `created_at`, `resolved_at` | `ON DELETE CASCADE` vers `analyses.id` ; index sur `analysis_id`, `status` |
| `notifications` | `id (UUID)`, `incident_id (FK nullable)`, `analysis_id (FK nullable)`, `kind`, `severity`, `title`, `message`, `read`, `created_at` | `ON DELETE SET NULL` ; index sur `read`, `kind`, `created_at` |
| `safety_profiles` | `id (UUID)`, `name (UNIQUE)`, `description`, `config (JSON)`, `created_at`, `updated_at` | Contrainte d’unicité sur `name` |
| `training_jobs` | `id (UUID)`, `experiment`, `status`, `config (JSON)`, `metrics (JSON)`, `log_path`, `error`, `created_at`, `finished_at` | Index sur `status`, `created_at` |
| `settings` | `key (String(40))`, `value (JSON)` | Stockage clé-valeur (`rules`, `active_model`) |

---

### 3.5 Frontend modulaire React 19 & TypeScript (`frontend/`)

- **Point d’entrée & shell (`main.tsx`)** : gère l’état global léger (`language` `fr`/`en`, `theme` `light`/`dark`/`system`, `sound`, `voice`), la barre latérale vers les 10 pages, le centre de notifications (polling 8 s) et les toasts temps réel.
- **Couche API (`api.ts` & `types.ts`)** : client `fetch` typé (`request`, `requestWithTotal`), dictionnaires complets de traduction (`equipmentLabel`, `equipmentStateLabel`, `observationLabel`, `stageLabel`), synthèse audio WebAudio (`playIncidentSound`) et synthèse vocale locale avec anti-spam (`speakText` via `window.speechSynthesis`).
- **Composants réutilisables (`components/`)** :
  - `AnalysisBriefing.tsx` : moteur d’interprétation HSE qui traduit l’état brut d’une analyse (en cours, critique spatial, non conforme, vérification, conforme, partiel, vide, échec) en verdict clair, recommandations actionnables, lecture vocale et copie presse-papiers.
  - `Common.tsx` : `StatusBadge` localisé, `PpeColorLegend` synchronisée avec la palette OpenCV/Pillow, `PeopleList` (fusionnant `equipment` requis et `observed` détectés avec phrase diagnostique par travailleur), `BeforeAfterSlider`.
  - `Charts.tsx` : graphiques SVG natifs sans dépendance externe lourde (donuts, barres horizontales, courbes d’évolution).
- **10 pages métier autonomes (`pages/`)** : `OverviewPage`, `LiveDetectionPage`, `VideoAnalysisPage`, `ImageAnalysisPage`, `HistoryPage`, `IncidentsPage`, `AnalyticsPage`, `ModelLabPage`, `SafetyRulesPage` (incluant l’éditeur SVG interactif de polygones ROI), `SettingsPage`.

---

## 4. Processus de mise en place du début jusqu’à la fin

Voici la chronologie technique réelle suivie pour concevoir, entraîner, valider et industrialiser SafeWork AI :

### Phase 1 — Audit et préparation scientifique du dataset
1. **Préservation de la source** : l’archive officielle Ultralytics `datasets/construction-ppe.zip` est conservée intacte (jamais écrasée).
2. **Audit automatisé (`ai/datasets/prepare.py`)** :
   - Décodage intégral des **1 000 images JPEG** et contrôle du manifeste SHA-256.
   - Vérification des **14 863 boîtes englobantes** : **94 dépassements d’arrondi** (`< 0` ou `> 1`) détectés et bornés proprement dans la copie de travail (`resources/datasets/construction-ppe/`).
   - Détection de proximité visuelle entre images : **2 candidats trop proches** de la validation ont été écartés afin d’éviter toute fuite de données (*data leakage*).
   - Génération d’un split reproductible (`seed=42`) : **678 train / 200 validation officielle / 120 test interne réservé**, avec génération de `dataset.yaml` et `audit.json`.
3. **Exploration (`ai/datasets/explore.py`)** : production des graphiques de distribution des 12 classes, tailles d’objets et exemples annotés dans `experiments/dataset-audit/`.

### Phase 2 — Entraînement, évaluation, benchmark et publication SHA-256
1. **Validation rapide (*smoke test*)** : `make train-smoke` (1 epoch sur 5 % du train) pour valider la chaîne PyTorch MPS + Ultralytics avant l’entraînement long.
2. **Entraînement complet (`ai/training/train.py`)** : `YOLO26n` sur **100 epochs**, `imgsz=640`, `batch=8`, `patience=20`, `seed=42`, sur **Apple M5 MPS** (durée totale : **0,975 h** → expérience `experiments/20261210T205043.663014Z`).
3. **Évaluation indépendante (`ai/training/evaluate.py`)** : mesure sur les **120 images du split test réservé** (1 601 instances), génération de `metrics.json`, `report.md`, matrices de confusion et courbes PR/F1.
4. **Publication cryptographique (`ai/training/publish.py`)** : copie vérifiée vers `storage/models/best.pt` (5,45 Mo) accompagnée de son manifeste `evaluated.json` contenant son empreinte **SHA-256**.
5. **Benchmark & optimisation d’inférence (`ai/training/benchmark.py`)** : mesure de latence réelle (`20.15 ms` médiane / `48.65 FPS` à `640 px`) puis validation empirique sur les 120 images test du gain `800 px + TTA` (`mAP@50` : `0.792 → 0.811`, `mAP@50–95` : `0.592 → 0.616`).

### Phase 3 — Moteur de règles HSE, suivi temporel, dangers spatiaux et rendu bilingue
1. Implémentation de `assess()` par régions anatomiques relatives + gestion rigoureuse de l’incertitude (`PRESENT`, `ABSENT`, `NOT_VISIBLE`, `UNCERTAIN`) et capture des 5 EPI dans `observed`.
2. Implémentation de `TemporalFilter` (confirmation sur durée réelle, tolérance aux micro-scintillements dans `max_gap_seconds`, déduplication, auto-clôture) couplé à `BYTETracker`.
3. Ajout des fonctionnalités industrielles : seuils par classe (`DEFAULT_CLASS_THRESHOLDS`), alertes spatiales (`forklift_proximity`, `zone_intrusion` par ray-casting), floutage RGPD (`anonymize_faces`).
4. Refonte du rendu visuel `annotate()` en Pillow TrueType UTF-8 bilingue (`fr`/`en`), code couleur distinct sur les 5 EPI, algorithme anti-collision des pastilles et bandeau HUD récapitulatif.

### Phase 4 — Backend modulaire FastAPI, streaming vidéo/RTSP, PDF et Active Learning
1. Mise en place de PostgreSQL 16 via `docker-compose.yml` et des migrations Alembic (`0001` schéma initial, `0002` tables `notifications`, `safety_profiles`, `training_jobs`).
2. Découpage du backend en 5 routeurs métier (`system`, `rules`, `models`, `analysis`, `incidents`), schémas Pydantic v2 (`schemas.py`) et accesseurs dynamiques (`config.py`).
3. Implémentation de `worker.py` : analyse image unitaire & par lot (≤20), streaming vidéo FFmpeg H.264, `BoundedCameraReader` USB/RTSP avec reconnexion auto, persistance des incidents ponctuels (`persist_image_incidents`) et temporels (`persist_events`), notifications avec cooldown et pilotage d’entraînements locaux.
4. Ajout des exports PDF/CSV/JSON bilingues (`?lang=fr|en` avec `_session_verdict` ReportLab) et du module Active Learning (`ai/datasets/active_learning.py` exportant les incidents revus en archive ZIP au format YOLO).

### Phase 5 — Interface React 19, Briefing HSE dynamique et synthèse vocale
1. Architecture modulaire React 19 + TypeScript strict + TanStack Query v5 + Vite 7 (proxy `/api` et `/ws` vers `:8765`).
2. Construction des 10 pages métier, de l’éditeur SVG de zones ROI, du comparateur avant/après, de la légende couleur des 5 EPI (`PpeColorLegend`) et du centre de notifications.
3. Création de `AnalysisBriefing.tsx` pour produire un verdict clair, des recommandations HSE actionnables et une lecture vocale directe (`Web Speech API`) dans la langue choisie, avec annonces vocales en direct sur `/live`.

### Phase 6 — Assurance qualité, sécurité local-first, tests et CI GitHub Actions
1. Rédaction d’une suite complète de **38 tests automatisés** :
   - `tests/test_compliance.py` (23 tests : scénarios anatomiques, incertitude, filtre temporel, seuils/classe, zones ROI, chariot élévateur, RGPD, 5 EPI `observed`, rendu bilingue FR/EN).
   - `tests/test_dataset.py` (6 tests : validation archive, bornage, déduplication, génération YAML).
   - `tests/test_api.py` (9 tests d’intégration sur serveur Uvicorn réel + base SQLite temporaire : santé, règles, profils, notifications, images, lot, historique, Active Learning ZIP, rapports PDF FR/EN, sécurité/validation).
2. Centralisation de la configuration dans `pyproject.toml`, ajout de `make check` (`ruff check` + `pytest` + `tsc --noEmit && vite build`), configuration de la CI `.github/workflows/ci.yml` et des standards collaborateurs (`SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, templates GitHub).

---

## 5. Modèle de sécurité et confidentialité RGPD

- **Surface réseau restreinte** : écoute par défaut sur `127.0.0.1` ; `TrustedHostMiddleware` + vérification stricte de l’en-tête `Origin` local (`local_origin`) sur les requêtes mutantes et les connexions WebSocket.
- **Validation des entrées médias & flux** : vérification des extensions autorisées, taille maximale bornée (`MAX_BYTES = 256 Mo`), décodage réel Pillow (`img.verify()` + protection *DecompressionBomb*), résolution plafonnée à 24 Mpx, validation stricte des schémas URL RTSP/HTTP (`validate_stream_url`) avec masquage des identifiants dans les noms de session.
- **Intégrité des modèles et absence d’injection shell** : chargement restreint aux dossiers locaux approuvés (`storage/models/` vérifié par SHA-256 et `experiments/` vérifié par intégrité ZipFile), protection contre le *path traversal* et les liens symboliques, invocations `ffmpeg` et sous-processus Python strictement en liste d’arguments (`shell=False`).
- **Confidentialité & rétention** : aucune reconnaissance faciale, floutage gaussien local activable par défaut dans les règles ou par analyse (`blur_faces`), et script de purge automatique des médias anciens (`scripts/retention.py`, 30 jours par défaut).

---

## 6. Métriques de performance, validation et limites techniques

### Résultats mesurés sur le jeu de test réservé (120 images, 1 601 instances)

| Mode d’inférence | Precision | Recall | mAP@50 | mAP@50–95 | Usage dans SafeWork AI |
| --- | ---: | ---: | ---: | ---: | --- |
| `imgsz=640`, sans TTA | `0.878` | `0.740` | `0.792` | `0.592` | Vidéo & Live temps réel (~48–50 FPS) |
| `imgsz=800`, sans TTA | `0.843` | `0.771` | `0.809` | `0.608` | Option rapide haute résolution |
| **`imgsz=800`, avec TTA (`augment=True`)** | **`0.840`** | **`0.767`** | **`0.811`** | **`0.616`** | **Analyse d’image par défaut (haute précision)** |

### Vérifications automatisées (`make check`)
- `ruff check ai backend tests scripts` : **0 erreur**.
- `pytest` : **38/38 tests passés**.
- `npm --prefix frontend run build` (`tsc --noEmit && vite build`) : **0 erreur TypeScript, bundle production valide**.

### Limites techniques connues
1. **Absence de vidéos annotées dans le dataset public** : les métriques au niveau incident (taux réel de fausses alertes temporelles sur flux continu) ne sont pas mesurables à partir d’images statiques ; elles doivent être calibrées sur site via le paramètre `confirmation_seconds` et la boucle **Active Learning**.
2. **Petite taille de `no_goggle`** : classe la plus difficile (`mAP@50 = 0.262`) sur les plans larges ; le mode Haute Précision `800 px` et le seuil calibré (`0.28–0.30`) améliorent nettement la sensibilité mais ne remplacent pas un cadrage caméra adapté.
3. **Aide à la décision uniquement** : SafeWork AI ne constitue pas un équipement de sécurité certifié au sens réglementaire et doit toujours rester supervisé par un responsable HSE.
