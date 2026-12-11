# SafeWork AI

**Intelligent Vision for Safer Workplaces.**

[![CI](https://github.com/Salif50/safework-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Salif50/safework-ai/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-059669.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![React + TypeScript](https://img.shields.io/badge/Frontend-React%2019%20%2B%20TypeScript-3178C6.svg)](https://react.dev/)
[![YOLO26](https://img.shields.io/badge/CV-Ultralytics%20YOLO26-111F68.svg)](https://docs.ultralytics.com/)

**SafeWork AI** est une plateforme locale et autonome de surveillance de la sécurité sur chantier et en entrepôt par **vision par ordinateur**. Elle analyse des **photos** (seules ou par lot), des **vidéos**, des **webcams** et des **caméras IP / RTSP** pour vérifier automatiquement si chaque travailleur porte ses équipements de protection individuelle (**EPI** : casque, gilet, gants, chaussures, lunettes) et détecter les dangers (chariot élévateur trop proche, intrusion en zone interdite).

Tout fonctionne **100 % en local sur votre machine** (GPU Apple Silicon **MPS**, NVIDIA **CUDA** ou **CPU**), sans aucun envoi d’images vers le cloud et sans reconnaissance faciale.

---

## Sommaire

1. [Comprendre SafeWork AI en 2 minutes (guide débutant)](#1-comprendre-safework-ai-en-2-minutes-guide-débutant)
2. [Architecture globale expliquée simplement](#2-architecture-globale-expliquée-simplement)
3. [Comment YOLO fonctionne dans SafeWork AI (pas à pas)](#3-comment-yolo-fonctionne-dans-safework-ai-pas-à-pas)
4. [Fonctionnalités principales](#4-fonctionnalités-principales)
5. [Organisation des fichiers du dépôt](#5-organisation-des-fichiers-du-dépôt)
6. [Prérequis & Installation (macOS, Linux, Windows)](#6-prérequis--installation-macos-linux-windows)
7. [Base de données PostgreSQL & variables d’environnement](#7-base-de-données-postgresql--variables-denvironnement)
8. [Dataset Construction-PPE : téléchargement et préparation](#8-dataset-construction-ppe--téléchargement-et-préparation)
9. [Entraînement, évaluation et publication du modèle YOLO26](#9-entraînement-évaluation-et-publication-du-modèle-yolo26)
10. [Résultats réellement mesurés](#10-résultats-réellement-mesurés)
11. [Démarrage de l’application et guide d’utilisation](#11-démarrage-de-lapplication-et-guide-dutilisation)
12. [API REST & WebSocket](#12-api-rest--websocket)
13. [Tests, qualité et rétention des médias](#13-tests-qualité-et-rétention-des-médias)
14. [Sécurité, confidentialité et dépannage](#14-sécurité-confidentialité-et-dépannage)
15. [Petit glossaire IA (pour tout comprendre sans jargon)](#15-petit-glossaire-ia-pour-tout-comprendre-sans-jargon)
16. [Licences, limites et roadmap](#16-licences-limites-et-roadmap)

---

## 1. Comprendre SafeWork AI en 2 minutes (guide débutant)

Imaginez un **assistant de sécurité HSE numérique** qui regarde une photo ou une caméra de chantier à votre place :

1. Vous envoyez une **image**, un **lot d’images**, une **vidéo**, ou vous démarrez votre **webcam / caméra IP**.
2. L’intelligence artificielle (**YOLO26**) repère instantanément :
   - chaque **travailleur**,
   - ses **5 EPI** (**Casque**, **Gilet**, **Gants**, **Chaussures**, **Lunettes**) — qu’ils soient **portés** ou **explicitement absents**,
   - les **chariots élévateurs** à proximité.
3. Un **moteur de règles métier** vérifie que chaque équipement appartient bien au bon travailleur (un casque posé sur une table ne compte pas !) et déclenche une alerte si une règle est enfreinte.
4. SafeWork AI vous affiche :
   - **l’image ou la vidéo annotée en couleurs** avec des textes clairs dans votre langue (**Français ou Anglais**),
   - un **briefing HSE compréhensible** (avec recommandations concrètes et lecture vocale possible),
   - un **tableau de bord**, un **historique complet**, des **alertes sonores/vocales** et des **rapports PDF / CSV / JSON**.

---

## 2. Architecture globale expliquée simplement

SafeWork AI est organisé en **4 grandes briques indépendantes**, comme une cuisine professionnelle où chacun a un rôle précis :

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│  1. FRONTEND — Ce que vous voyez dans votre navigateur (React + TypeScript)  │
│     • Pages : Tableau de bord, Direct/RTSP, Vidéo, Image/Lot, Historique,    │
│       Incidents, Statistiques, Règles & Zones, Laboratoire IA, Paramètres    │
│     • Briefing HSE bilingue (FR/EN), synthèse vocale, graphiques SVG         │
└─────────────────────────────┬────────────────────────▲───────────────────────┘
                              │ Requêtes HTTP (REST)   │ Mises à jour temps réel
                              │ (envoi photo/vidéo)    │ (WebSocket + flux MJPEG)
                              ▼                        │
┌──────────────────────────────────────────────────────────────────────────────┐
│  2. BACKEND — Le chef d’orchestre (FastAPI + Worker Python)                  │
│     • Reçoit vos fichiers/caméras, vérifie leur sécurité et leur format      │
│     • Découpe les vidéos image par image (OpenCV / FFmpeg H.264)             │
│     • Lance les analyses en arrière-plan sans bloquer l’interface            │
│     • Génère les rapports PDF/CSV/JSON et l’export Active Learning (ZIP)     │
└──────────────┬───────────────────────────────────────────────┬───────────────┘
               │ Appelle le moteur IA                          │ Enregistre les résultats
               ▼                                               ▼
┌─────────────────────────────────────────┐   ┌────────────────────────────────┐
│  3. MOTEUR IA (dossier ai/)             │   │  4. MÉMOIRE LOCALE             │
│  • YOLO26n : détecte personnes & EPI    │   │  • PostgreSQL 16 (Docker) :    │
│  • ByteTrack : suit chaque travailleur  │   │    sessions, incidents,        │
│  • compliance.py : vérifie les règles,  │   │    notifications, règles       │
│    zones interdites & chariots          │   │  • Disque (storage/) :         │
│  • temporal_filter.py : anti-faux-pos.  │   │    images/vidéos annotées,     │
│  • detector.py : couleurs, RGPD, FR/EN  │   │    captures d’incidents, best.pt│
└─────────────────────────────────────────┘   └────────────────────────────────┘
```

### Pourquoi cette séparation est puissante ?
- **Le Frontend (`frontend/`)** ne fait aucun calcul lourd : il reste fluide et réactif, s’adapte au thème clair/sombre et change instantanément de langue (`FR` / `EN`).
- **Le Backend (`backend/`)** est découpé en **5 routeurs métier** (`system`, `rules`, `models`, `analysis`, `incidents`) pour rester clair et maintenable.
- **Le Moteur IA (`ai/`)** est 100 % autonome : il peut être testé, entraîné et évalué en ligne de commande sans même démarrer le site web.
- **PostgreSQL 16** tourne dans un conteneur Docker isolé (`127.0.0.1:55434`), tandis que Python/PyTorch tourne **nativement sur votre ordinateur** afin d’exploiter directement votre GPU (Apple Silicon **MPS** ou NVIDIA **CUDA**).

Pour le détail technique complet (stack détaillée, algorithmes internes, schéma PostgreSQL et processus de mise en place de A à Z), consultez **[DOC.md](DOC.md)** et [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## 3. Comment YOLO fonctionne dans SafeWork AI (pas à pas)

### Qu’est-ce que YOLO ?
**YOLO** signifie **« You Only Look Once »** (*Vous ne regardez qu’une seule fois*).
C’est une famille de réseaux de neurones spécialisée dans la **détection d’objets**. Contrairement aux anciens algorithmes lents qui découpaient une image en milliers de morceaux, YOLO analyse l’image entière **en une seule passe** et renvoie instantanément une liste de détections :
- **Quoi ?** (la *classe*, ex. `helmet`, `vest`, `no_helmet`, `Person`…)
- **Où ?** (une boîte rectangulaire `[x1, y1, x2, y2]` en pixels)
- **À quel point est-il sûr ?** (un *score de confiance* entre `0 %` et `100 %`, ex. `94 %`).

SafeWork AI utilise **YOLO26n** (*nano*, le format le plus léger et rapide d’Ultralytics : seulement **5,45 Mo** pour ~2,4 millions de paramètres), capable d’analyser **~48 à 50 images par seconde** en local.

### Les 12 classes apprises par le modèle (et leur code couleur)
Le modèle `storage/models/best.pt` a été entraîné sur le jeu de données officiel **Construction-PPE** pour reconnaître **12 classes précises** :

| Élément détecté | Classe YOLO (porté) | Classe YOLO (absent) | Couleur sur l’image | Texte affiché (FR / EN) |
| --- | --- | --- | --- | --- |
| **Casque** | `helmet` | `no_helmet` | 🔵 Cyan (`#0EA5E9`) / 🔴 Rouge | `Casque` / `Sans casque` (`Helmet` / `No helmet`) |
| **Gilet** | `vest` | `no_vest` | 🟢 Vert (`#16A34A`) / 🔴 Rouge | `Gilet` / `Sans gilet` (`Vest` / `No vest`) |
| **Gants** | `gloves` | `no_gloves` | 🟣 Violet (`#9333EA`) / 🔴 Rouge | `Gants` / `Sans gants` (`Gloves` / `No gloves`) |
| **Chaussures** | `boots` | `no_boots` | 🟠 Ambre (`#D97706`) / 🔴 Rouge | `Chaussures` / `Sans chaussures` (`Boots` / `No boots`) |
| **Lunettes** | `goggles` | `no_goggle` | 🩵 Turquoise (`#0D9488`) / 🔴 Rouge | `Lunettes` / `Sans lunettes` (`Goggles` / `No goggles`) |
| **Travailleur** | `Person` | — | Vert / Rouge / Ambre / Gris selon conformité | `Travailleur #1 · Conforme` (`Worker #1 · Compliant`) |
| **Chariot élévateur** | `forklift` | — | 🟧 Orange (`#EA580C`) | `Chariot élévateur` (`Forklift`) |

> **Point clé très important** : YOLO n’a pas seulement appris à reconnaître les équipements *présents*, il a aussi appris à reconnaître les **absences explicites** (`no_helmet`, `no_vest`, `no_goggle`, `no_gloves`, `no_boots`).
> Pourquoi ? Parce que si un ouvrier est vu de dos ou caché derrière un mur, on ne voit pas ses lunettes : SafeWork AI le marque alors **« Non visible / Indéterminé »** au lieu de l’accuser à tort ! Une infraction (`Non conforme`) n’est levée que lorsqu’une **absence réelle** est explicitement observée.

### Le trajet complet d’une image (les 6 étapes du pipeline IA)

```text
  [Photo / Frame vidéo / Caméra]
                │
                ▼
  ÉTAGE 1 : Inférence YOLO26n  (ai/inference/detector.py)
  • Image fixe : haute précision 800 px + multi-échelle (TTA) pour capter les petits EPI
  • Vidéo / Live : 640 px ultra-rapide pour garder 30–50 FPS fluides
                │
                ▼
  ÉTAGE 2 : Seuils intelligents par classe  (ai/rules/compliance.py)
  • Grands objets (personne, casque, gilet) : seuil ~40–45 %
  • Petits objets (gants, chaussures, lunettes) : seuil calibré ~28–32 %
    → Permet de bien repérer les lunettes et gants sans créer de faux positifs !
                │
                ▼
  ÉTAGE 3 : Association anatomique par personne  (ai/rules/compliance.py)
  • Découpe virtuellement chaque travailleur en 5 zones du corps :
      ┌──────────────┐  ← Tête : Casque + Lunettes
      │   [Torse]    │  ← Torse : Gilet haute visibilité
      │  [Bras/Mains]│  ← Extrémités latérales : Gants
      │   [Pieds]    │  ← Bas du corps : Chaussures
      └──────────────┘
  • Un casque posé sur une table ou tenu à la main est ignoré !
  • Tous les 5 EPI détectés sont rattachés au travailleur (champ `observed`).
                │
                ▼
  ÉTAGE 4 : Suivi & Filtrage temporel  (ByteTrack + ai/rules/temporal_filter.py)
  • En vidéo & direct, ByteTrack donne un identifiant stable (#1, #2, #3...) à chaque personne.
  • Si une absence dure moins de X secondes (configurable, défaut 3 s), l’état reste
    « En vérification » (PENDING) → élimine les fausses alertes d’une demi-seconde !
  • Dès que l’ouvrier remet son casque, l’incident est automatiquement clôturé (RESOLVED).
                │
                ▼
  ÉTAGE 5 : Sécurité spatiale & Confidentialité RGPD
  • Proximité chariot élévateur : alerte critique si un travailleur est trop proche d’un forklift.
  • Zones de danger (ROI) : polygones dessinés dans Règles → alerte intrusion ou EPI supplémentaires.
  • Floutage RGPD (optionnel) : floute localement la zone visage/tête avant sauvegarde.
                │
                ▼
  ÉTAGE 6 : Rendu visuel couleur FR/EN + Briefing HSE + Sauvegarde
  • Dessine les boîtes colorées, étiquettes UTF-8 sans chevauchement et bandeau HUD dans la langue active.
  • Enregistre la session, les incidents, les captures JPEG et les notifications dans PostgreSQL.
  • Affiche un briefing HSE clair + recommandations + lecture vocale + export PDF bilingue.
```

### Comment le modèle YOLO26n a-t-il été entraîné ?
Au départ, un modèle YOLO préentraîné (`yolo26n.pt`) sait reconnaître des voitures, des chiens ou des chaises, mais **pas** des équipements de chantier. On utilise donc le **Transfer Learning** (apprentissage par transfert) :

1. **Préparation propre du dataset (`ai/datasets/prepare.py`)** :
   - On part des **1 000 photos annotées** de Construction-PPE (14 863 boîtes vérifiées).
   - On les sépare en **3 groupes strictement séparés** :
     - **678 images d’entraînement (`train`)** : les exemples que YOLO étudie pour apprendre.
     - **200 images de validation (`val`)** : un examen blanc à chaque étape pour vérifier qu’il progresse sans apprendre par cœur.
     - **120 images de test réservé (`test`)** : un examen final jamais vu pendant l’entraînement, pour mesurer objectivement sa vraie performance.
2. **Entraînement sur 100 epochs (`ai/training/train.py`)** :
   - Une *epoch* = le modèle passe une fois sur les 678 photos d’entraînement et ajuste ses poids pour réduire ses erreurs.
   - Après 100 epochs (~58 minutes sur Apple M5 MPS), le meilleur checkpoint (`best.pt`) est sauvegardé automatiquement.
3. **Évaluation & Publication sécurisée (`ai/training/evaluate.py` + `publish.py`)** :
   - Le modèle est évalué sur les 120 images de test, puis publié vers `storage/models/best.pt` avec son empreinte cryptographique **SHA-256** (`evaluated.json`) afin que l’application ne charge jamais un fichier corrompu ou inconnu.
4. **Boucle d’amélioration continue (Active Learning)** :
   - Lorsque vous corrigez ou validez des incidents dans l’interface (*Faux positif*, *Résolu*, *Pris en compte*), le **Laboratoire IA** peut exporter ces cas difficiles en archive **ZIP au format YOLO** prête à ré-entraîner le modèle pour le rendre encore plus précis sur vos propres chantiers !

---

## 4. Fonctionnalités principales

### Quatre sources d’analyse sur le même moteur IA
- **Détection en direct & Caméras IP / RTSP (`/live`)** : webcam locale USB/MacBook ou flux réseau `rtsp://` / `http://` avec reconnexion automatique, file bornée (`maxsize=2`), suivi **ByteTrack**, compteurs temps réel, enregistrement MP4 H.264, alertes sonores et **annonces vocales bilingues (FR / EN)**.
- **Analyse d’image & par lot (`/images`)** : analyse d’1 à **20 images simultanées**, haute précision multi-échelle (`800 px` + TTA), comparateur interactif **avant / après**, zoom plein écran, légende couleur des 5 EPI, diagnostic par travailleur et persistance des incidents ponctuels.
- **Analyse vidéo (`/videos`)** : import `MP4`, `MOV`, `AVI`, `MKV`, traitement en streaming (faible empreinte RAM), progression en direct + ETA, réencodage **MP4 H.264**, saut direct aux horodatages des incidents dans le lecteur vidéo.
- **Historique complet (`/history`)** : recherche, filtres par source/statut, consultation complète des sessions passées (média annoté, incidents liés, briefing HSE, suppression propre).

### Briefing HSE bilingue, Sécurité avancée & Laboratoire IA
- **Briefing HSE intelligent (`FR` / `EN`)** : message clair pendant et après chaque analyse (critique spatial, EPI manquants par type, conformité, conseils de visibilité caméra), boutons **Écouter** (voix locale) et **Copier**, et **rapports PDF entièrement bilingues**.
- **Règles de sécurité & Zones de danger (`/rules`)** : profils prédéfinis (`Construction`, `Mining`, `Warehouse`, `Manufacturing`) + profils personnalisés, éditeur visuel de **zones polygonales (ROI)** (interdites ou avec EPI renforcés), alertes de **proximité chariot élévateur**, seuils de confiance par classe, et **floutage RGPD des visages**.
- **Incidents & Statistiques (`/incidents`, `/analytics`)** : workflow complet (`OPEN`, `ACKNOWLEDGED`, `RESOLVED`, `FALSE_POSITIVE`, `ARCHIVED`), captures JPEG annotées, notifications persistantes, exports **PDF / CSV / JSON**.
- **Laboratoire IA (`/models`)** : inspection et activation sécurisée des checkpoints, benchmark FPS/latence, courbes d’entraînement, matrice de confusion, lancement/annulation d’entraînements locaux et **export Active Learning YOLO ZIP**.

---

## 5. Organisation des fichiers du dépôt

```text
safeworkia/
├── .github/                    # CI GitHub Actions + templates Issues & Pull Requests
├── .ia/                        # Spécifications, audit, décisions, tâches et journal vérifié
├── ai/                         # Moteur IA & Computer Vision (autonome)
│   ├── configs/                # training.yaml, inference.yaml, compliance.yaml
│   ├── datasets/               # prepare.py, explore.py, active_learning.py (export YOLO ZIP)
│   ├── inference/              # detector.py (YOLO26 + ByteTrack + RGPD + annotations couleur FR/EN)
│   ├── notebooks/              # Notebooks Jupyter d’analyse, entraînement et évaluation
│   ├── rules/                  # compliance.py (5 EPI, seuils/classe, ROI, forklift), temporal_filter.py
│   └── training/               # train.py, evaluate.py, publish.py, benchmark.py, export.py, runtime.py
├── backend/                    # API FastAPI modulaire + Worker + PostgreSQL / Alembic
│   ├── app/
│   │   ├── main.py             # Point d’entrée FastAPI (lifespan, sécurité, montage routers)
│   │   ├── config.py           # Constantes, règles par défaut, profils prédéfinis
│   │   ├── schemas.py          # Schémas Pydantic v2 & validation flux RTSP/IP
│   │   ├── database.py         # Modèles SQLAlchemy 2 (analyses, incidents, notifications, profiles, jobs)
│   │   ├── worker.py           # Exécution asynchrone, caméra bornée USB/RTSP, FFmpeg H.264, training
│   │   └── routers/            # Routes par domaine (system, rules, models, analysis, incidents)
│   └── migrations/             # Migrations Alembic versionnées (0001, 0002)
├── frontend/                   # Application web React 19 + TypeScript strict + Vite
│   ├── public/shield.svg       # Logo SVG SafeWork AI
│   └── src/
│       ├── api.ts, types.ts    # Client API typé, traductions, audio & synthèse vocale locale
│       ├── components/         # AnalysisBriefing.tsx, Charts.tsx (SVG), Common.tsx (légende EPI, badges)
│       ├── pages/              # 10 pages (Overview, Live, Video, Image/Batch, History, Incidents, Analytics, ModelLab, Rules, Settings)
│       ├── main.tsx            # Shell applicatif, sidebar, notifications, toasts, routeur
│       └── style.css           # Design system émeraude/ardoise (clair/sombre/système)
├── docs/                       # ARCHITECTURE.md (guide technique collaborateur)
├── scripts/                    # services.py (make dev/stop), retention.py, verify_media.py
├── tests/                      # test_compliance.py, test_dataset.py, test_api.py (38 tests)
├── docker-compose.yml          # PostgreSQL 16 (port local 55434)
├── pyproject.toml              # Configuration centralisée Pytest & Ruff
├── .editorconfig               # Conventions multi-éditeurs
├── Makefile                    # Commandes unifiées (`make help`, `make check`, `make dev`)
├── requirements.txt            # Dépendances Python
├── .env.example                # Exemple de configuration locale
└── README.md                   # Ce document
```

> **Astuce Apple Silicon** : le moteur IA et le backend FastAPI s’exécutent **nativement sur macOS** pour exploiter directement le GPU Apple via PyTorch **MPS**. Seul PostgreSQL 16 tourne dans Docker Compose (un conteneur Linux Docker ne peut pas accéder nativement à Metal/MPS).

---

## 6. Prérequis & Installation (macOS, Linux, Windows)

| Outil | Version recommandée | Rôle |
| --- | --- | --- |
| **Python** | `3.12` (ou `3.11`) | Moteur IA, entraînement YOLO26 et backend FastAPI |
| **Node.js & npm** | Node `20+` | Frontend React + TypeScript + Vite |
| **Docker & Docker Compose** | Récent | Base de données locale PostgreSQL 16 |
| **FFmpeg** | Récent (`libx264`) | Encodage vidéo MP4 H.264 et détection caméras |
| **Git** | Récent | Gestion de version |

Espace disque conseillé : **~4 Go** disponibles.

### Sur macOS (Apple Silicon M1/M2/M3/M4/M5 — recommandé)

```sh
git clone https://github.com/Salif50/safework-ai.git
cd safework-ai

brew install ffmpeg python@3.12
make setup
make doctor
```

### Sur Linux (CPU ou GPU NVIDIA CUDA)

```sh
git clone https://github.com/Salif50/safework-ai.git
cd safework-ai

sudo apt-get update && sudo apt-get install -y python3.12 python3.12-venv ffmpeg
make setup
make doctor
```

Sur une machine équipée d’un GPU NVIDIA compatible CUDA, `select_device("auto")` sélectionne automatiquement le GPU CUDA (`0`), sinon le CPU (`cpu`).

### Sur Windows (WSL2 recommandé ou PowerShell)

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

## 7. Base de données PostgreSQL & variables d’environnement

Un fichier d’exemple `.env.example` est fourni à la racine :

```env
DATABASE_URL=postgresql+psycopg://safework:safework@127.0.0.1:55434/safework
SAFEWORK_WEIGHTS=storage/models/best.pt
SAFEWORK_STORAGE=storage/sessions
SAFEWORK_DEVICE=auto
SAFEWORK_MAX_UPLOAD_BYTES=268435456
SAFEWORK_RETENTION_DAYS=30
```

Démarrez PostgreSQL 16 dans Docker puis appliquez les migrations Alembic :

```sh
make db-up
make migrate
```

PostgreSQL écoute uniquement en local sur `127.0.0.1:55434` (base `safework`, utilisateur `safework`).

---

## 8. Dataset Construction-PPE : téléchargement et préparation

L’archive volumineuse du dataset **n’est pas versionnée dans Git** pour garder le dépôt léger.

### 1. Télécharger le dataset officiel Construction-PPE

- **Lien direct officiel (permanent)** : [`construction-ppe.zip` (Ultralytics Assets Release)](https://github.com/ultralytics/assets/releases/download/v0.0.0/construction-ppe.zip)
- **Page officielle** : [Ultralytics Construction-PPE Dataset](https://docs.ultralytics.com/datasets/detect/construction-ppe/)

```sh
mkdir -p datasets
curl -L -o datasets/construction-ppe.zip \
  https://github.com/ultralytics/assets/releases/download/v0.0.0/construction-ppe.zip
```

### 2. Inspecter, préparer et explorer le dataset

```sh
# Vérifier l’archive sans l’extraire
make dataset-check

# Extraire en préservant le ZIP d’origine, valider 1 000 JPEG + 14 863 boîtes
# et créer les splits train (678) / val (200) / test (120)
make dataset-prepare

# Générer les graphiques exploratoires dans experiments/dataset-audit/
make dataset-explore
```

---

## 9. Entraînement, évaluation et publication du modèle YOLO26

```sh
# 1. Télécharger les poids préentraînés officiels yolo26n.pt
make weights

# 2. Validation rapide du pipeline (1 epoch, 5 % du train)
make train-smoke

# 3. Entraînement complet (100 epochs, imgsz=640, batch=8, patience=20, seed=42)
make train
# (Pour forcer le CPU : make train DEVICE=cpu)

# 4. Évaluation indépendante sur le jeu de test réservé (120 images)
.venv/bin/python -m ai.training.evaluate \
  experiments/<NOM_EXPERIENCE>/weights/best.pt \
  --output experiments/<NOM_EXPERIENCE>/test-evaluation

# 5. Publier le modèle validé vers storage/models/best.pt + empreinte SHA-256
make publish-model EXPERIMENT=experiments/<NOM_EXPERIENCE>

# 6. Mesurer les FPS et la latence réels sur votre machine
make benchmark \
  CHECKPOINT=storage/models/best.pt \
  IMAGE=resources/datasets/construction-ppe/construction-ppe/images/val/<IMAGE>.jpg
```

Exportation optionnelle vers ONNX ou Core ML :

```sh
.venv/bin/python -m ai.training.export storage/models/best.pt --format onnx --imgsz 640
```

---

## 10. Résultats réellement mesurés

Les métriques ci-dessous ont été mesurées sur l’entraînement réel **YOLO26n** (`experiments/20261210T205043.663014Z`, 100 epochs en 0,975 h sur Apple M5 MPS) sur la répartition préparée (678 train / 200 val / 120 test réservé, 1 601 instances de test).

### Métriques globales (incluant le mode Haute Précision image)

| Configuration / Partition | Images | Precision | Recall | mAP@50 | mAP@50–95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Validation officielle (`640 px`) | 200 | `0.900` | `0.683` | `0.757` | `0.540` |
| Test réservé (`640 px`, temps réel vidéo/live) | 120 | `0.878` | `0.740` | `0.792` | `0.592` |
| Test réservé (`800 px`, rapide haute résolution) | 120 | `0.843` | `0.771` | `0.809` | `0.608` |
| **Test réservé (`800 px` + TTA, mode image par défaut)** | **120** | **`0.840`** | **`0.767`** | **`0.811`** | **`0.616`** |

### Détail par classe (test réservé — comparaison `640 px` vs `800 px + TTA`)

| Classe | mAP@50 (`640 px`) | mAP@50 (`800 px + TTA`) | Gain |
| --- | ---: | ---: | ---: |
| `Person` | `0.977` | **`0.981`** | `+0.4 pt` |
| `vest` (Gilet) | `0.922` | **`0.954`** | `+3.2 pts` |
| `helmet` (Casque) | `0.914` | **`0.927`** | `+1.3 pt` |
| `goggles` (Lunettes) | `0.914` | **`0.924`** | `+1.0 pt` |
| `forklift` (Chariot) | `0.920` | `0.911` | `-0.9 pt` |
| `gloves` (Gants) | `0.846` | **`0.873`** | `+2.7 pts` |
| `boots` (Chaussures) | `0.818` | **`0.842`** | `+2.4 pts` |
| `no_vest` | `0.760` | **`0.791`** | `+3.1 pts` |
| `no_boots` | `0.771` | **`0.774`** | `+0.3 pt` |
| `no_helmet` | `0.708` | **`0.774`** | **`+6.6 pts`** |
| `no_gloves` | `0.692` | **`0.743`** | **`+5.1 pts`** |
| `no_goggle` | `0.262` | `0.245` | classe très petite |

### Vitesse d’inférence mesurée (`640 px`, pipeline complet `Detector.predict`)
- **Apple M5 MPS (30 runs)** : médiane **`20.15 ms`** · **`48.65 FPS`** (inférence batch pure : `7.04 ms/image`).
- **Apple Silicon CPU (15 runs)** : médiane **`20.08 ms`** · **`49.64 FPS`**.

---

## 11. Démarrage de l’application et guide d’utilisation

### Démarrage rapide en une commande

```sh
make dev     # Démarre PostgreSQL, applique les migrations, lance Backend (:8765) + Frontend (:5173)
make stop    # Arrête proprement tous les services
make help    # Affiche toutes les commandes disponibles
```

- **Interface Web** : `http://127.0.0.1:5173`
- **API & Documentation interactive Swagger** : `http://127.0.0.1:8765/docs`

### Bien utiliser chaque page
- **Analyse d’image (`/images`)** : glissez 1 à 20 photos, laissez le mode **Haute précision multi-échelle** activé, observez les 5 EPI colorés et traduits dans votre langue, comparez avant/après et exportez en JPG, PDF (FR/EN), CSV ou JSON.
- **Détection en direct (`/live`)** : choisissez votre webcam ou une URL `rtsp://`, activez éventuellement les **annonces vocales FR/EN** dans *Paramètres* (`/settings`) et suivez les alertes en temps réel.
- **Analyse vidéo (`/videos`)** : importez un fichier vidéo, suivez la progression et l’ETA, cliquez sur chaque incident horodaté pour sauter directement au bon moment dans le lecteur H.264.
- **Règles de sécurité (`/rules`)** : cochez les EPI obligatoires, dessinez des **zones interdites** directement sur l’aperçu, activez le **floutage RGPD** et ajustez les seuils par classe.
- **Laboratoire IA (`/models`)** : changez de checkpoint, lancez un benchmark ou un entraînement, ou exportez vos incidents vérifiés en **Active Learning YOLO ZIP**.

---

## 12. API REST & WebSocket

Toutes les routes sont versionnées sous `/api/v1` :

| Domaine | Endpoints principaux |
| --- | --- |
| **Système & Notifications** | `GET /health`, `GET /system/info`, `GET /system/devices`, `GET /cameras`, `GET /notifications`, `PATCH /notifications/{id}/read`, `POST /notifications/read-all` |
| **Analyses & Historique** | `POST /analysis/images`, `POST /analysis/images/batch`, `POST /analysis/videos`, `POST /analysis/videos/{id}/cancel`, `POST /live/sessions`, `POST /live/sessions/{id}/stop`, `POST /live/sessions/{id}/snapshot`, `GET /live/sessions/{id}/stream`, `GET /sessions`, `GET /sessions/{id}`, `DELETE /sessions/{id}` |
| **Incidents & Rapports** | `GET/PATCH/DELETE /incidents/{id}`, `GET /incidents/{id}/snapshot`, `GET /analytics/{overview,incidents,compliance,sessions}`, `GET /reports/sessions/{id}?format=pdf\|csv\|json&lang=fr\|en`, `GET /reports/incidents?format=csv\|pdf\|json&lang=fr\|en` |
| **Règles & Profils** | `GET/PATCH /safety-rules`, `GET/POST /safety-rules/profiles`, `PATCH/DELETE /safety-rules/profiles/{id}` |
| **Modèles & Active Learning** | `GET /models`, `GET /models/active`, `POST /models/{id}/activate`, `POST /models/{id}/benchmark`, `GET /models/experiments`, `POST /training/jobs`, `GET /active-learning/summary`, `POST /active-learning/export`, `GET /active-learning/download/{id}` |
| **WebSocket** | `WS /api/v1/ws/{session_id}` (`SESSION_STARTED`, `DETECTION_RESULT`, `ANALYSIS_PROGRESS`, `INCIDENT_CREATED`, `INCIDENT_RESOLVED`, `ANALYSIS_COMPLETED`, `SESSION_STOPPED`, `ERROR`, `HEARTBEAT`) |

---

## 13. Tests, qualité et rétention des médias

Une seule commande vérifie l’ensemble du projet (linter Python + 38 tests unitaires/API + vérification TypeScript + build Vite) :

```sh
make check
```

Ou individuellement :

```sh
make test                      # 38 tests (conformité, dataset, API, PDF FR/EN, RGPD, ROI, Active Learning)
make lint                      # Vérification statique Python (Ruff)
make format                    # Formatage automatique Python
npm --prefix frontend run build
```

Nettoyage automatique des vieux médias locaux (30 jours par défaut) :

```sh
.venv/bin/python -m scripts.retention           # Aperçu sans suppression
.venv/bin/python -m scripts.retention --apply   # Supprime les médias expirés (préserve DB & dataset)
```

---

## 14. Sécurité, confidentialité et dépannage

### Sécurité & confidentialité (voir [SECURITY.md](SECURITY.md))
- Exposition limitée à `127.0.0.1` / `localhost` (`TrustedHostMiddleware` + contrôle d’origine sur les mutations et WebSocket).
- Validation stricte des uploads (extension, taille max, décodage réel Pillow/OpenCV, limite 24 Mpx) et des URLs RTSP/IP (masquage des identifiants dans les logs/noms).
- Chargement des modèles restreint aux checkpoints locaux vérifiés (**SHA-256** / intégrité d’archive).
- **Zéro reconnaissance faciale**, **floutage RGPD local optionnel** et **zéro envoi d’images vers le cloud**.

### Résolution rapide des problèmes
- **« Modèle EPI indisponible » (HTTP 503)** : vérifiez que `storage/models/best.pt` existe (après `make train && make publish-model`) ou définissez `SAFEWORK_WEIGHTS`.
- **« PostgreSQL indisponible » (HTTP 503)** : ouvrez Docker Desktop puis lancez `make db-up && make migrate`.
- **Caméra bloquée sur macOS** : autorisez l’accès caméra à votre Terminal / IDE dans *Réglages Système → Confidentialité et sécurité → Appareil photo*.
- **Port `8765` ou `5173` occupé** : lancez `make stop` avant `make dev`.
- **Repli CPU forcé** : `SAFEWORK_DEVICE=cpu make backend`.

---

## 15. Petit glossaire IA (pour tout comprendre sans jargon)

| Terme | Explication très simple |
| --- | --- |
| **YOLO (You Only Look Once)** | Modèle IA qui repère en une seule passe tous les objets d’une image (personnes, casques, gilets…) et donne leurs coordonnées. |
| **Classe** | Catégorie d’objet que le modèle a appris à reconnaître (ex. `helmet`, `vest`, `no_helmet`, `forklift`). |
| **Score de confiance (`%`)** | Niveau de certitude du modèle sur une détection (ex. `92 %` = presque certain). |
| **Seuil (threshold)** | Score minimum en dessous duquel une détection est ignorée pour éviter les erreurs. |
| **Inférence** | Action d’utiliser un modèle déjà entraîné pour analyser une nouvelle image ou vidéo. |
| **Dataset / Split (`train`, `val`, `test`)** | Collection de photos étiquetées séparée en photos d’apprentissage (`train`), d’examen blanc (`val`) et d’examen final (`test`). |
| **Epoch** | Un passage complet du modèle sur toutes les images d’entraînement pendant l’apprentissage. |
| **Precision / Recall** | *Precision* = quand l’IA dit « casque », a-t-elle raison ? *Recall* = parmi tous les vrais casques présents, combien en a-t-elle trouvés ? |
| **mAP@50** | Note globale (de `0` à `1`) qui combine précision et rappel : plus on est proche de `1.0`, meilleur est le modèle. |
| **TTA (Test-Time Augmentation)** | Technique qui fait regarder la même photo sous plusieurs échelles/miroirs au modèle puis fusionne les résultats : plus précis sur les petits EPI (gants, lunettes). |
| **ByteTrack** | Algorithme qui suit la même personne d’une image à l’autre dans une vidéo (`Travailleur #1`, `#2`…) pour vérifier la durée d’une infraction. |
| **ROI (Zone d’intérêt)** | Polygone dessiné sur l’image caméra pour définir une zone dangereuse ou interdite. |
| **Active Learning** | Boucle vertueuse qui réutilise les incidents corrigés par un humain pour ré-entraîner et améliorer le modèle IA. |

---

## 16. Licences, limites et roadmap

### Licences
- **Code source SafeWork AI** : licence **[MIT](LICENSE)**.
- **Dataset Construction-PPE** : licence **CC BY 4.0** ([Ultralytics Construction-PPE](https://docs.ultralytics.com/datasets/detect/construction-ppe/)).
- **Ultralytics YOLO** : consultez la [licence Ultralytics](https://www.ultralytics.com/license) (AGPL-3.0 / licence commerciale) avant toute exploitation commerciale.

### Limites connues
- SafeWork AI est une **aide à la décision HSE** et ne remplace pas un contrôle réglementaire certifié ni la supervision humaine.
- La classe `no_goggle` reste la plus petite et la plus difficile (`mAP@50 = 0.262`) sur les plans larges ; rapprocher la caméra ou utiliser le mode Haute Précision `800 px` améliore la lisibilité.

### Roadmap
- Comparaison systématique **YOLO26n vs YOLO26s vs YOLO26m** dans le Laboratoire IA.
- Déploiement optimisé **Core ML / ONNX Runtime** sur Apple Silicon et edge devices.
- Évaluation sur des séquences vidéo multi-caméras de terrain annotées.
