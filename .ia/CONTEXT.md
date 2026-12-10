# SAFEWORK AI — FULL PROJECT IMPLEMENTATION

## 1. Rôle et mission

Tu dois agir comme une équipe complète composée de :

- Senior AI Engineer.
- Computer Vision Engineer.
- Machine Learning Researcher.
- Senior Software Architect.
- Senior Backend Engineer.
- Senior Frontend Engineer.
- UI/UX Designer.
- DevOps Engineer.
- QA Engineer.

Ta mission est de concevoir, développer, entraîner, tester et documenter une application complète, professionnelle et fonctionnelle appelée **SafeWork AI**.

Ne construis pas une simple démonstration. Construis une véritable plateforme de Computer Vision spécialisée dans la sécurité industrielle, capable d'évoluer vers un produit commercial.

Tu dois travailler de manière autonome, méthodique et progressive, en prenant les décisions techniques nécessaires tout en documentant tes choix.

---

## 2. Présentation du projet

**Nom :** SafeWork AI

**Slogan :** Intelligent Vision for Safer Workplaces.

SafeWork AI est une plateforme intelligente de surveillance et d'analyse de la sécurité industrielle basée sur Computer Vision, Deep Learning et YOLO.

Elle permet de détecter automatiquement les travailleurs, leurs équipements de protection individuelle (EPI) et les éventuelles violations des règles de sécurité.

Les secteurs ciblés sont :

- Entreprises minières.
- Chantiers de construction.
- Usines industrielles.
- Entrepôts.
- Industries manufacturières.
- Zones logistiques.
- Entreprises énergétiques.

La première version doit fonctionner entièrement en local sur un MacBook équipé d'une puce Apple Silicon M5.

L'application ne doit pas dépendre d'une API d'intelligence artificielle externe.

---

## 3. Contraintes fondamentales

Respecte impérativement les contraintes suivantes :

1. Utiliser un véritable modèle YOLO.
2. Effectuer un véritable entraînement à partir du dataset fourni.
3. Ne jamais simuler les résultats de détection.
4. Ne jamais inventer les métriques d'entraînement.
5. Ne jamais utiliser des statistiques fictives dans le dashboard de production.
6. Exploiter l'accélération GPU Apple MPS lorsqu'elle est disponible.
7. Prévoir un fallback CPU en cas d'incompatibilité.
8. Exécuter le moteur IA nativement sur macOS.
9. Permettre le fonctionnement hors ligne après installation des dépendances et téléchargement des poids nécessaires.
10. Séparer le moteur IA, le backend et le frontend.
11. Produire du code maintenable, typé, testé et documenté.
12. Ne jamais considérer un équipement non détecté comme automatiquement absent.
13. Ne pas implémenter de reconnaissance faciale ou d'identification biométrique des travailleurs.
14. Ne jamais présenter le système comme un dispositif de sécurité certifié.
15. Ne jamais déclarer une fonctionnalité terminée sans avoir effectué les vérifications correspondantes.

---

## 4. Analyse initiale du projet

Avant d'écrire le code :

- Inspecter le répertoire de travail.
- Identifier le dataset déjà téléchargé.
- Rechercher les archives ZIP et les dossiers de données existants.
- Identifier les éventuels fichiers YAML.
- Inspecter les images et les annotations.
- Déterminer le format réel du dataset.
- Vérifier la version de Python.
- Identifier l'architecture matérielle.
- Vérifier la disponibilité de PyTorch MPS.
- Vérifier l'espace disque disponible.
- Identifier les dépendances existantes.
- Vérifier les versions compatibles des technologies.
- Consulter les documentations officielles nécessaires.

Ne pas télécharger un autre dataset si celui fourni est valide.

Ne pas supprimer ou modifier les fichiers originaux du dataset.

Créer un rapport initial dans `.ia/PROJECT_AUDIT.md`.

---

## 5. Stack technique

### Intelligence artificielle

- Python 3.12, ou Python 3.11 si nécessaire pour la compatibilité.
- Ultralytics YOLO26.
- YOLO26 Nano comme modèle initial.
- PyTorch.
- Torchvision.
- Apple Metal Performance Shaders (MPS).
- OpenCV.
- NumPy.
- Pandas.
- Pillow.
- Scikit-learn.
- Matplotlib.
- ByteTrack pour le suivi des personnes.
- Jupyter Notebook pour les expérimentations.
- FFmpeg pour le traitement et l'encodage vidéo.

Si YOLO26 présente une incompatibilité réelle, utiliser une version stable de YOLO compatible avec l'environnement et documenter précisément la décision.

### Backend

- FastAPI.
- Pydantic v2.
- SQLAlchemy 2.
- Alembic.
- PostgreSQL.
- WebSocket.
- Uvicorn.
- Pytest.
- Ruff.

### Frontend

- React.
- TypeScript strict.
- Vite.
- Tailwind CSS.
- shadcn/ui.
- Lucide Icons.
- TanStack Query.
- React Router.
- Zustand pour les états globaux nécessaires.
- Recharts.
- React Hook Form.
- Zod.
- i18next.

### Infrastructure

- Docker Compose.
- PostgreSQL dans Docker.
- Backend et moteur IA exécutables nativement sur macOS.
- Frontend exécutable nativement ou dans Docker.
- Makefile pour simplifier les commandes.
- Variables d'environnement.
- Git.

Ne pas placer l'inférence MPS dans un conteneur Linux Docker en supposant que celui-ci peut accéder directement au GPU Apple.

---

## 6. Organisation du projet

Créer une architecture de type monorepo.

```text
safework-ai/
├── .ia/
│   ├── CONTEXT.md
│   ├── PROJECT_AUDIT.md
│   ├── REQUIREMENTS.md
│   ├── ARCHITECTURE.md
│   ├── AI_SPECIFICATIONS.md
│   ├── DATASET.md
│   ├── DESIGN_SYSTEM.md
│   ├── API_SPECIFICATIONS.md
│   ├── ROADMAP.md
│   ├── TASKS.md
│   ├── DECISIONS.md
│   └── PROGRESS.md
│
├── ai/
│   ├── configs/
│   │   ├── training.yaml
│   │   ├── inference.yaml
│   │   └── compliance.yaml
│   ├── datasets/
│   ├── notebooks/
│   │   ├── 01_dataset_analysis.ipynb
│   │   ├── 02_model_training.ipynb
│   │   └── 03_model_evaluation.ipynb
│   ├── training/
│   │   ├── train.py
│   │   ├── evaluate.py
│   │   ├── benchmark.py
│   │   └── export.py
│   ├── inference/
│   │   ├── detector.py
│   │   ├── tracker.py
│   │   ├── predictor.py
│   │   ├── preprocessing.py
│   │   └── postprocessing.py
│   ├── sources/
│   │   ├── camera.py
│   │   ├── image.py
│   │   └── video.py
│   ├── rules/
│   │   ├── association.py
│   │   ├── compliance.py
│   │   ├── temporal_filter.py
│   │   └── incidents.py
│   ├── visualization/
│   │   ├── annotations.py
│   │   └── colors.py
│   ├── utils/
│   └── tests/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/
│   │   ├── workers/
│   │   ├── websocket/
│   │   ├── database/
│   │   └── main.py
│   ├── migrations/
│   ├── tests/
│   └── pyproject.toml
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── features/
│   │   ├── layouts/
│   │   ├── pages/
│   │   ├── hooks/
│   │   ├── services/
│   │   ├── stores/
│   │   ├── types/
│   │   ├── locales/
│   │   │   ├── fr/
│   │   │   └── en/
│   │   ├── utils/
│   │   └── App.tsx
│   └── package.json
│
├── resources/
│   ├── datasets/
│   │   ├── raw/
│   │   └── processed/
│   ├── pretrained/
│   ├── test_images/
│   └── test_videos/
│
├── storage/
│   ├── models/
│   ├── uploads/
│   ├── outputs/
│   ├── snapshots/
│   ├── incidents/
│   ├── reports/
│   └── logs/
│
├── experiments/
├── scripts/
├── tests/
├── docs/
├── docker-compose.yml
├── pyproject.toml
├── Makefile
├── .env.example
├── .gitignore
├── AGENTS.md
└── README.md
```

Cette architecture peut être améliorée si nécessaire, mais toute modification importante doit être justifiée dans `.ia/DECISIONS.md`.

Éviter les duplications de logique et les dépendances circulaires.

---

## 7. Préparation du dataset

Le dataset Construction-PPE a déjà été téléchargé par le propriétaire du projet.

Tu dois le rechercher automatiquement dans le répertoire de travail.

### 7.1 Extraction et inspection

- Identifier l'archive ou le dossier existant.
- Extraire les données de manière sécurisée si nécessaire.
- Conserver les fichiers originaux.
- Identifier les dossiers d'entraînement et de validation.
- Vérifier les correspondances entre images et annotations.
- Identifier les classes réelles.
- Vérifier les identifiants de classes.
- Vérifier les coordonnées des bounding boxes.
- Identifier les images corrompues.
- Identifier les annotations invalides.
- Identifier les fichiers manquants.
- Identifier les images dupliquées.
- Vérifier les risques de fuite de données entre les différents splits.

### 7.2 Classes attendues

Le dataset Construction-PPE est susceptible de contenir les classes suivantes :

- helmet
- gloves
- vest
- boots
- goggles
- Person
- no_helmet
- no_goggle
- no_gloves
- no_boots
- forklift
- no_vest

Ne pas supposer que ces classes et leurs identifiants sont exacts.

Les récupérer depuis le véritable fichier YAML du dataset et vérifier leur cohérence avec les annotations.

Créer une couche de normalisation des noms de classes pour que le reste de l'application ne dépende pas directement des identifiants numériques.

### 7.3 Analyse exploratoire des données

Produire une véritable analyse exploratoire comprenant :

- Nombre total d'images.
- Nombre d'images par split.
- Nombre d'annotations.
- Distribution des classes.
- Distribution des tailles d'images.
- Distribution des bounding boxes.
- Classes sous-représentées.
- Images sans annotations.
- Exemples d'images annotées.
- Analyse des déséquilibres.
- Identification des anomalies.
- Vérification des doublons.

Créer les graphiques et les rapports correspondants.

### 7.4 Préparation des données

Conserver les splits officiels lorsqu'ils sont valides.

Si aucun jeu de test indépendant n'est disponible, créer un split approprié en évitant les doublons et les images provenant d'une même séquence dans plusieurs ensembles.

Ne jamais utiliser le jeu de test final pour sélectionner les hyperparamètres.

Créer un fichier `dataset.yaml` valide et reproductible.

Documenter la provenance et la licence du dataset.

---

## 8. Entraînement réel du modèle YOLO

Utiliser une approche de Transfer Learning.

### 8.1 Modèle initial

Utiliser les poids préentraînés `yolo26n.pt`.

Télécharger les poids depuis une source officielle Ultralytics uniquement si le fichier n'est pas déjà disponible.

### 8.2 Détection du matériel

Implémenter une sélection automatique du périphérique :

- MPS si disponible et compatible.
- CUDA si disponible sur un autre environnement.
- CPU dans les autres cas.

Journaliser le périphérique effectivement utilisé.

Ne jamais prétendre utiliser le GPU si l'entraînement s'effectue sur le CPU.

### 8.3 Configuration initiale

Utiliser comme point de départ :

```yaml
model: yolo26n.pt
epochs: 100
imgsz: 640
batch: 8
workers: 0
patience: 20
seed: 42
optimizer: auto
device: auto
```

Ces paramètres doivent être configurables.

Adapter la taille du batch à la mémoire disponible.

Effectuer d'abord un smoke test avec une ou deux epochs pour vérifier le pipeline.

Si le smoke test réussit, lancer l'entraînement complet lorsque les ressources le permettent.

### 8.4 Fonctionnalités d'entraînement

Implémenter :

- Configuration YAML.
- Reprise d'entraînement depuis un checkpoint.
- Early stopping.
- Sauvegarde des meilleurs poids.
- Sauvegarde du dernier checkpoint.
- Journalisation des epochs.
- Suivi des pertes.
- Suivi des métriques.
- Gestion des erreurs.
- Reproductibilité.
- Versionnement des expériences.
- Possibilité de comparer plusieurs modèles.

### 8.5 Résultats attendus

Générer réellement :

```text
experiments/
└── experiment_001/
    ├── weights/
    │   ├── best.pt
    │   └── last.pt
    ├── results.csv
    ├── results.png
    ├── confusion_matrix.png
    ├── metrics.json
    ├── training_config.yaml
    └── experiment_report.md
```

Les fichiers de poids ne doivent jamais être simulés ou remplacés par des fichiers vides.

Si l'entraînement ne peut pas être terminé, conserver les checkpoints disponibles et documenter la cause réelle.

---

## 9. Évaluation scientifique du modèle

Implémenter un pipeline d'évaluation indépendant.

Calculer les métriques réellement disponibles :

- Precision.
- Recall.
- F1-score.
- mAP@50.
- mAP@50:95.
- IoU.
- Métriques par classe.
- Matrice de confusion.
- Courbe Precision-Recall.
- Courbe F1-Confidence.
- Temps d'inférence.
- FPS.
- Consommation mémoire lorsque mesurable.
- Taux de fausses alertes.
- Taux de violations manquées.

Les deux dernières métriques nécessitent des scénarios annotés au niveau des incidents. Si ces annotations ne sont pas disponibles, indiquer que les métriques ne sont pas encore mesurables.

Créer un rapport scientifique expliquant les résultats, les limites, les erreurs et les pistes d'amélioration.

Ne pas inventer de seuil de performance atteint.

Prévoir une comparaison future entre YOLO26n, YOLO26s et YOLO26m.

---

## 10. Moteur d'inférence

Construire un moteur d'inférence centralisé et réutilisable.

Il doit pouvoir :

- Charger un modèle entraîné.
- Vérifier la validité des poids.
- Sélectionner le périphérique de calcul.
- Recevoir une image.
- Effectuer les prédictions.
- Retourner les classes détectées.
- Retourner les bounding boxes.
- Retourner les scores de confiance.
- Générer une image annotée.
- Mesurer la latence.
- Calculer les FPS.
- Filtrer les classes.
- Modifier le seuil de confiance.
- Gérer les erreurs.

Le modèle doit être chargé une seule fois par processus d'inférence lorsque cela est possible.

Éviter de recharger le modèle à chaque requête ou à chaque frame.

Prévoir une gestion contrôlée de la concurrence et de la mémoire GPU.

Si aucun modèle entraîné n'est disponible, afficher clairement un état « Modèle non disponible » et les instructions nécessaires pour effectuer l'entraînement.

Ne pas utiliser silencieusement un modèle COCO généraliste pour simuler une détection spécialisée des EPI.

---

## 11. Les trois modes de détection

Le même moteur d'inférence doit être utilisé pour les trois modes.

### 11.1 Live Detection — Caméra en temps réel

Permettre à l'utilisateur de :

- Sélectionner une caméra disponible.
- Démarrer la caméra intégrée du MacBook.
- Utiliser une webcam externe.
- Arrêter la caméra.
- Visualiser le flux vidéo en temps réel.
- Afficher les bounding boxes.
- Afficher les classes détectées.
- Afficher les scores de confiance.
- Suivre les personnes.
- Afficher les identifiants temporaires de tracking.
- Afficher le nombre de travailleurs présents.
- Afficher le nombre de travailleurs conformes.
- Afficher le nombre de travailleurs non conformes.
- Afficher le nombre de situations indéterminées.
- Afficher les FPS et la latence.
- Déclencher des alertes.
- Capturer une image annotée.
- Enregistrer une session vidéo si l'utilisateur l'active.

Utiliser la caméra native via OpenCV pour la première version locale.

Le backend doit gérer l'ouverture et la fermeture de la caméra.

Ne pas ouvrir plusieurs fois le même périphérique.

Libérer correctement les ressources à l'arrêt.

Prévoir une architecture de capture avec une file bornée pour éviter l'accumulation des frames et l'augmentation de la latence.

Transmettre les résultats au frontend via WebSocket et un flux vidéo approprié.

### 11.2 Video Detection — Analyse d'une vidéo enregistrée

Permettre à l'utilisateur d'importer une vidéo.

Formats attendus :

- MP4.
- MOV.
- AVI.
- MKV.

Vérifier les codecs réellement supportés.

Fonctionnalités :

- Drag and drop.
- Sélection d'un fichier.
- Validation du type et de la taille.
- Aperçu de la vidéo originale.
- Démarrage de l'analyse.
- Progression réelle du traitement.
- Nombre de frames traitées.
- Temps écoulé.
- Estimation du temps restant lorsque calculable.
- Possibilité d'annuler l'analyse.
- Détection des personnes et EPI.
- Tracking des personnes.
- Détection des violations.
- Horodatage des incidents dans la vidéo.
- Génération d'une vidéo annotée.
- Lecture de la vidéo traitée.
- Comparaison avec la vidéo originale.
- Téléchargement de la vidéo annotée.
- Export des incidents.
- Génération d'un rapport d'analyse.

Les vidéos longues doivent être traitées en arrière-plan, sans bloquer les requêtes HTTP.

Ne jamais charger une vidéo entière en mémoire.

Utiliser FFmpeg lorsque nécessaire pour produire une vidéo compatible avec les navigateurs, notamment MP4 H.264.

### 11.3 Image Detection — Analyse d'une photo

Permettre à l'utilisateur d'importer une image.

Formats attendus :

- JPG.
- JPEG.
- PNG.
- WEBP.

Fonctionnalités :

- Drag and drop.
- Sélection du fichier.
- Aperçu de l'image originale.
- Analyse réelle.
- Affichage de l'image annotée.
- Comparaison avant/après.
- Zoom.
- Affichage des bounding boxes.
- Affichage des classes.
- Affichage des scores de confiance.
- Nombre de personnes détectées.
- Nombre d'équipements détectés.
- Résultats de conformité par personne.
- Téléchargement de l'image annotée.
- Export JSON.
- Export CSV.
- Génération d'un rapport PDF.

Ne pas appliquer de tracking temporel à une image statique.

Les non-conformités détectées sur une image doivent être présentées comme des observations ponctuelles.

---

## 12. Moteur intelligent de conformité

La détection d'objets seule ne suffit pas.

Il faut déterminer si chaque travailleur porte effectivement les équipements requis.

### 12.1 Association des équipements

Implémenter un algorithme permettant d'associer chaque équipement à la bonne personne.

Utiliser selon les besoins :

- Bounding box containment.
- Intersection over Union.
- Intersection over Area.
- Distance spatiale.
- Régions corporelles relatives.
- Position du centre des équipements.
- Association exclusive des équipements lorsque pertinente.

Exemples :

- Un casque doit correspondre à la région de la tête.
- Un gilet doit correspondre à la région du torse.
- Des gants doivent correspondre aux régions des mains.
- Des chaussures doivent correspondre à la région des pieds.

Un casque tenu dans la main ne doit pas être considéré comme porté.

Un casque posé sur une table ne doit pas rendre une personne conforme.

Un équipement porté par une personne ne doit pas être attribué automatiquement à une autre personne proche.

Prévoir une stratégie pour les personnes qui se chevauchent.

Si l'association reste ambiguë, retourner un état indéterminé.

### 12.2 États de conformité

Chaque personne doit pouvoir avoir l'un des états suivants :

- COMPLIANT.
- NON_COMPLIANT.
- UNKNOWN.
- PENDING.

Chaque équipement doit pouvoir avoir l'un des états suivants :

- PRESENT.
- ABSENT.
- NOT_VISIBLE.
- UNCERTAIN.

Un équipement non détecté n'est pas automatiquement absent.

Prendre en compte :

- Les occlusions.
- Les personnes partiellement visibles.
- Les équipements hors champ.
- Les faibles scores de confiance.
- Les mauvaises conditions d'éclairage.
- Les prédictions contradictoires.

### 12.3 Règles de sécurité

Permettre de configurer les équipements obligatoires.

Configuration initiale :

```yaml
required_ppe:
  helmet: true
  vest: true
  gloves: false
  goggles: false
  boots: false

confidence_threshold: 0.5
violation_confirmation_seconds: 3
```

Les règles doivent être modifiables depuis l'interface utilisateur.

Prévoir plusieurs profils de sécurité :

- Standard construction.
- Mining.
- Warehouse.
- Manufacturing.
- Custom.

Les profils sont des configurations techniques personnalisables et non des normes réglementaires certifiées.

### 12.4 Filtrage temporel

Pour les flux vidéo :

- Suivre les personnes avec ByteTrack.
- Maintenir un état par identifiant temporaire.
- Confirmer les violations sur plusieurs observations.
- Utiliser des timestamps réels.
- Éviter les alertes répétitives.
- Gérer les disparitions temporaires.
- Fermer les incidents lorsque la situation est résolue.
- Réinitialiser le tracker entre les sessions.

Pour les vidéos enregistrées, utiliser le temps de la vidéo et non la vitesse d'exécution du traitement.

La durée de confirmation doit être configurable.

---

## 13. Gestion des incidents

Créer un véritable module de gestion des incidents.

Chaque incident doit contenir :

- Identifiant unique.
- Identifiant de session.
- Type de source.
- Identifiant temporaire du travailleur.
- Type de violation.
- Équipement concerné.
- Niveau de sévérité configuré.
- Date de création.
- Horodatage vidéo si applicable.
- Date de résolution.
- Durée.
- Score de confiance.
- Capture annotée si activée.
- Statut.
- Commentaire du responsable.
- Modèle utilisé.
- Version des règles utilisées.

Statuts :

- OPEN.
- ACKNOWLEDGED.
- RESOLVED.
- FALSE_POSITIVE.

Fonctionnalités :

- Liste des incidents.
- Recherche.
- Filtres.
- Pagination.
- Tri.
- Consultation des détails.
- Confirmation manuelle.
- Marquage comme faux positif.
- Résolution.
- Export CSV.
- Export PDF.
- Suppression contrôlée.

Les événements doivent être dédupliqués.

Une violation persistante ne doit pas générer un nouvel incident à chaque frame.

---

## 14. Système d'alertes

Implémenter :

- Notifications visuelles.
- Toast notifications.
- Alerte sonore configurable.
- Badge du nombre d'incidents ouverts.
- Centre de notifications.
- Transmission WebSocket.

Prévoir un mécanisme de cooldown.

Permettre à l'utilisateur de désactiver les alertes sonores.

Les alertes doivent être déclenchées uniquement à partir des résultats réels du moteur de conformité.

---

## 15. Interface utilisateur

Créer une application web professionnelle, moderne, minimaliste et responsive.

Le design doit correspondre à une véritable plateforme SaaS industrielle.

### 15.1 Identité visuelle

Nom : SafeWork AI.

Créer un logo SVG simple combinant éventuellement un bouclier et un élément de vision artificielle.

Palette proposée :

```text
Primary:       #059669
Primary Dark:  #047857
Background:    #F8FAFC
Surface:       #FFFFFF
Border:        #E2E8F0
Text Primary:  #0F172A
Text Muted:    #64748B
Success:       #16A34A
Warning:       #D97706
Danger:        #DC2626
```

Utiliser une typographie moderne telle qu'Inter.

Prévoir :

- Mode clair.
- Mode sombre.
- Mode système.
- Français.
- Anglais.

Le changement de langue et de thème doit être disponible dans les paramètres et persister localement.

Éviter :

- Les gradients excessifs.
- Les animations inutiles.
- Les interfaces surchargées.
- Les couleurs trop agressives.
- Les composants génériques mal alignés.
- Les textes fictifs.

### 15.2 Navigation principale

Créer une sidebar avec :

- Overview.
- Live Detection.
- Video Analysis.
- Image Analysis.
- Incidents.
- Analytics.
- Model Lab.
- Safety Rules.
- Settings.

En français :

- Vue d'ensemble.
- Détection en direct.
- Analyse vidéo.
- Analyse d'image.
- Incidents.
- Statistiques.
- Laboratoire IA.
- Règles de sécurité.
- Paramètres.

Créer un header contenant :

- Breadcrumb.
- État du moteur IA.
- Notifications.
- Sélecteur de langue.
- Sélecteur de thème.

---

## 16. Dashboard principal

Créer un dashboard basé exclusivement sur les données réellement enregistrées.

Afficher :

- Nombre de sessions analysées.
- Nombre d'incidents.
- Nombre d'incidents ouverts.
- Nombre d'observations conformes.
- Nombre d'observations non conformes.
- Nombre d'observations indéterminées.
- Taux de conformité.
- Distribution des violations.
- Évolution temporelle des incidents.
- Répartition des sources analysées.
- Dernières analyses.
- Derniers incidents.
- État du modèle IA.
- État des services.

Définir clairement la méthode de calcul de chaque indicateur.

Ne pas compter une personne comme un nouveau travailleur à chaque frame.

Ne pas présenter les identifiants temporaires de tracking comme des identités uniques entre plusieurs sessions.

Exclure les observations indéterminées du dénominateur du taux de conformité et afficher leur proportion séparément.

Lorsque les données sont absentes, afficher des empty states professionnels.

---

## 17. Page Live Detection

Cette page constitue une fonctionnalité centrale.

Organisation :

- Zone vidéo principale.
- Panneau latéral des détections.
- Sélecteur de caméra.
- Bouton démarrer/arrêter.
- Bouton capture.
- Bouton enregistrement.
- Paramètres d'inférence.
- Liste des personnes suivies.
- Liste des équipements détectés.
- Alertes en direct.
- Indicateurs FPS et latence.

Utiliser des bounding boxes avec des couleurs cohérentes :

- Vert : personne conforme.
- Rouge : non-conformité confirmée.
- Orange : vérification en cours.
- Gris : situation indéterminée.
- Couleurs distinctes pour les classes d'équipements.

Permettre d'afficher ou masquer :

- Les bounding boxes.
- Les scores de confiance.
- Les identifiants de tracking.
- Les classes.
- Les équipements.
- Les informations de conformité.

---

## 18. Page Model Lab

Créer une page spécialisée pour la gestion et l'observation des modèles IA.

Afficher :

- Nom du modèle actif.
- Version.
- Date d'entraînement.
- Dataset utilisé.
- Classes disponibles.
- Taille du modèle.
- Périphérique utilisé.
- Statut du modèle.
- Métriques réelles.
- Courbes d'entraînement.
- Matrice de confusion.
- Historique des expériences.
- Résultats par classe.
- Benchmark d'inférence.

Permettre :

- De sélectionner un modèle local validé.
- De consulter les expériences.
- De consulter les logs d'entraînement.
- De lancer un entraînement configuré si cette fonctionnalité peut être implémentée de manière robuste.
- De suivre sa progression.
- D'annuler proprement l'entraînement.
- De comparer plusieurs modèles.

Ne pas permettre le chargement arbitraire de fichiers de poids provenant de sources non fiables.

Si aucun entraînement n'a été réalisé, afficher clairement l'absence de métriques.

---

## 19. Base de données

Créer les modèles SQLAlchemy et les migrations Alembic nécessaires.

Entités principales :

### ModelVersion

Informations sur les modèles entraînés.

### TrainingExperiment

Informations sur les expériences, configurations et résultats d'entraînement.

### DetectionSession

Informations sur une session caméra, image ou vidéo.

### MediaAsset

Informations sur les fichiers importés et générés.

### DetectionObservation

Résultats de détection utiles à l'analyse.

### SafetyRule

Règles de sécurité configurables.

### SafetyProfile

Profils regroupant plusieurs règles.

### Incident

Violations détectées.

### Notification

Notifications générées.

### ApplicationSetting

Paramètres persistants.

Utiliser :

- UUID.
- Timestamps UTC.
- Contraintes d'intégrité.
- Clés étrangères.
- Index adaptés.
- Transactions.
- Migrations versionnées.

Ne pas stocker systématiquement toutes les frames vidéo dans PostgreSQL.

Utiliser le système de fichiers pour les médias et PostgreSQL pour les métadonnées.

Prévoir une politique configurable de rétention des données.

---

## 20. API REST

Créer une API versionnée sous `/api/v1`.

### Système

```text
GET /api/v1/health
GET /api/v1/system/info
GET /api/v1/system/devices
```

### Modèles

```text
GET  /api/v1/models
GET  /api/v1/models/active
GET  /api/v1/models/{id}
POST /api/v1/models/{id}/activate
```

### Entraînement

```text
POST /api/v1/training/jobs
GET  /api/v1/training/jobs
GET  /api/v1/training/jobs/{id}
POST /api/v1/training/jobs/{id}/cancel
GET  /api/v1/training/jobs/{id}/metrics
```

### Caméra

```text
GET  /api/v1/cameras
POST /api/v1/live/sessions
POST /api/v1/live/sessions/{id}/stop
POST /api/v1/live/sessions/{id}/snapshot
GET  /api/v1/live/sessions/{id}/stream
```

### Images

```text
POST /api/v1/analysis/images
GET  /api/v1/analysis/images/{id}
GET  /api/v1/analysis/images/{id}/result
```

### Vidéos

```text
POST /api/v1/analysis/videos
GET  /api/v1/analysis/videos/{id}
POST /api/v1/analysis/videos/{id}/cancel
GET  /api/v1/analysis/videos/{id}/result
```

### Incidents

```text
GET    /api/v1/incidents
GET    /api/v1/incidents/{id}
PATCH  /api/v1/incidents/{id}
DELETE /api/v1/incidents/{id}
```

### Règles

```text
GET    /api/v1/safety-rules
POST   /api/v1/safety-rules
PATCH  /api/v1/safety-rules/{id}
DELETE /api/v1/safety-rules/{id}
```

### Statistiques

```text
GET /api/v1/analytics/overview
GET /api/v1/analytics/incidents
GET /api/v1/analytics/compliance
```

### Rapports

```text
GET /api/v1/reports/sessions/{id}
GET /api/v1/reports/incidents
```

Documenter les endpoints avec OpenAPI.

Implémenter une gestion cohérente des erreurs HTTP.

Adapter les routes si nécessaire en documentant les modifications.

---

## 21. Communication WebSocket

Créer un système d'événements temps réel.

Types d'événements :

- SESSION_STARTED.
- SESSION_STOPPED.
- DETECTION_RESULT.
- INCIDENT_CREATED.
- INCIDENT_RESOLVED.
- ANALYSIS_PROGRESS.
- ANALYSIS_COMPLETED.
- TRAINING_PROGRESS.
- TRAINING_COMPLETED.
- ERROR.

Exemple de structure :

```json
{
  "type": "DETECTION_RESULT",
  "session_id": "uuid",
  "timestamp": "ISO-8601",
  "data": {
    "fps": 0,
    "latency_ms": 0,
    "persons": [],
    "detections": [],
    "incidents": []
  }
}
```

Cet exemple représente uniquement le contrat de données.

Les valeurs doivent être alimentées par les résultats réels.

Gérer :

- Reconnexion.
- Déconnexion.
- Heartbeat.
- Gestion des abonnements.
- Nettoyage des ressources.
- Backpressure.
- Limitation de la fréquence des messages.

---

## 22. Génération des rapports

Permettre la génération de rapports PDF professionnels.

Chaque rapport doit contenir :

- Logo SafeWork AI.
- Identifiant du rapport.
- Date de génération.
- Source analysée.
- Modèle utilisé.
- Règles de sécurité utilisées.
- Résumé de l'analyse.
- Statistiques réelles.
- Liste des incidents.
- Captures annotées disponibles.
- Horodatages.
- Limites de l'analyse.
- Mention indiquant que le rapport constitue une assistance à la décision.

Prévoir également les exports JSON et CSV.

---

## 23. Sécurité et confidentialité

Implémenter les protections suivantes :

- Validation stricte des fichiers importés.
- Vérification du contenu réel des médias.
- Limitation configurable de la taille des fichiers.
- Noms de fichiers sécurisés.
- Protection contre les path traversal.
- Protection contre les archives ZIP malveillantes.
- Gestion sécurisée des processus FFmpeg.
- Interdiction des commandes shell construites à partir d'entrées utilisateur non validées.
- CORS limité aux origines nécessaires.
- Gestion des erreurs sans divulgation de secrets.
- Variables d'environnement.
- Logs structurés.
- Suppression contrôlée des médias.
- Politique de rétention.
- Accès aux fichiers via des routes contrôlées.
- Chargement des poids uniquement depuis des sources approuvées.

Pour la V1 locale, limiter l'exposition réseau à localhost par défaut.

Si un accès réseau distant est ajouté, mettre en place une authentification et une autorisation adaptées avant de l'activer.

Ne pas envoyer les images des travailleurs vers des services externes.

Ne pas identifier les travailleurs par leur visage.

Documenter les licences des dépendances, notamment Ultralytics, ainsi que celles du dataset.

---

## 24. Optimisation des performances

Optimiser l'application pour Apple Silicon.

Implémenter :

- Inférence MPS lorsque compatible.
- Chargement unique du modèle.
- Frame skipping configurable.
- Files de traitement bornées.
- Résolution d'inférence configurable.
- Traitement vidéo en streaming.
- Gestion de la concurrence.
- Limitation des tâches lourdes simultanées.
- Réduction des copies mémoire.
- Libération des ressources.
- Mesure réelle des FPS.
- Mesure de la latence.

Prévoir une exportation future vers Core ML et ONNX.

Ne pas imposer Core ML dans la première version si cela complexifie inutilement le développement.

Effectuer des benchmarks réels avant de recommander des paramètres de performance.

---

## 25. Tests

Créer des tests unitaires, d'intégration et end-to-end.

### Tests IA

- Chargement du modèle.
- Validation du dataset.
- Normalisation des classes.
- Format des bounding boxes.
- Association casque/personne.
- Association gilet/personne.
- Gestion des occlusions.
- Gestion des prédictions contradictoires.
- Gestion des situations indéterminées.
- Filtrage temporel.
- Déduplication des incidents.
- Réinitialisation du tracker.

### Scénarios obligatoires

1. Personne avec casque et gilet.
2. Personne sans casque.
3. Personne sans gilet.
4. Personne sans aucun EPI.
5. Plusieurs personnes.
6. Casque tenu dans la main.
7. Casque posé à proximité.
8. Personne partiellement visible.
9. Personne de dos.
10. Image sans personne.
11. Faible luminosité.
12. Vidéo corrompue.
13. Caméra indisponible.
14. Modèle indisponible.
15. Perte temporaire du tracking.
16. Violation persistante.
17. Violation résolue.
18. Annulation d'une analyse vidéo.

### Tests backend

- Validation des API.
- Upload des fichiers.
- Gestion des sessions.
- Persistance des incidents.
- Gestion des règles.
- WebSocket.
- Transactions.
- Gestion des erreurs.

### Tests frontend

- Navigation.
- Changement de langue.
- Changement de thème.
- Upload d'image.
- Upload de vidéo.
- Affichage des résultats.
- Gestion des états de chargement.
- Gestion des erreurs.
- Empty states.
- Affichage responsive.

Les mocks sont autorisés uniquement dans les tests.

Les tests utilisant de véritables médias doivent être clairement distingués des tests synthétiques.

Ne jamais présenter un test synthétique comme une validation industrielle réelle.

---

## 26. Automatisation du développement

Créer un Makefile avec des commandes simples.

```bash
make setup
make doctor
make dataset-check
make dataset-prepare
make train-smoke
make train
make resume-training
make evaluate
make benchmark
make db-up
make migrate
make backend
make frontend
make dev
make test
make lint
make format
make stop
```

Les commandes doivent être réellement implémentées.

Créer également des scripts permettant :

- Installation de l'environnement.
- Vérification des dépendances.
- Préparation du dataset.
- Téléchargement des poids officiels.
- Entraînement.
- Évaluation.
- Lancement du projet.
- Arrêt propre des services.

Ne pas utiliser sudo ou modifier les paramètres système sans autorisation explicite.

---

## 27. Documentation

Créer un README complet contenant :

- Présentation du projet.
- Fonctionnalités.
- Architecture.
- Prérequis.
- Installation sur macOS.
- Installation sur Linux.
- Installation sur Windows lorsque possible.
- Configuration PostgreSQL.
- Préparation du dataset.
- Entraînement du modèle.
- Évaluation.
- Démarrage du backend.
- Démarrage du frontend.
- Utilisation de la caméra.
- Import d'une image.
- Import d'une vidéo.
- Résolution des problèmes.
- Licences.
- Limites.
- Roadmap.

Créer un fichier `AGENTS.md` décrivant les conventions de développement pour les futurs agents IA intervenant sur le projet.

Les fichiers `.ia/` doivent être maintenus à jour pendant toute l'implémentation.

---

## 28. Roadmap d'implémentation

Respecter l'ordre suivant.

### Phase 0 — Audit et spécifications

- Inspecter le projet.
- Inspecter le dataset.
- Vérifier l'environnement.
- Créer les fichiers `.ia/`.
- Établir les décisions architecturales.
- Définir les tâches et critères d'acceptation.

### Phase 1 — Dataset et Machine Learning

- Préparer les données.
- Réaliser l'analyse exploratoire.
- Télécharger les poids.
- Implémenter le pipeline d'entraînement.
- Exécuter un smoke test.
- Lancer l'entraînement réel.
- Évaluer le modèle.
- Générer les rapports.

### Phase 2 — Moteur Computer Vision

- Développer le moteur d'inférence.
- Implémenter les trois sources.
- Implémenter les annotations.
- Implémenter ByteTrack.
- Implémenter les règles de conformité.
- Tester les associations.
- Implémenter les incidents.

### Phase 3 — Backend

- Créer FastAPI.
- Configurer PostgreSQL.
- Créer les migrations.
- Développer les endpoints.
- Implémenter les tâches de traitement.
- Implémenter WebSocket.
- Tester les services.

### Phase 4 — Frontend

- Créer React et TypeScript.
- Implémenter le design system.
- Créer les layouts.
- Créer les pages.
- Implémenter le bilingue.
- Implémenter les thèmes.
- Connecter les API réelles.
- Connecter les événements WebSocket.

### Phase 5 — Intégration

- Intégrer le modèle réel.
- Tester la caméra.
- Tester les images.
- Tester les vidéos.
- Tester les incidents.
- Tester les rapports.
- Corriger les erreurs.

### Phase 6 — Qualité et optimisation

- Exécuter les tests.
- Effectuer les benchmarks.
- Optimiser les performances.
- Vérifier la sécurité.
- Vérifier les licences.
- Finaliser la documentation.

---

## 29. Critères d'acceptation finale

Le projet est considéré comme fonctionnel uniquement si :

- Le dataset réel est inspecté et validé.
- Un véritable modèle spécialisé PPE est entraîné ou un entraînement reproductible est disponible avec son état réel documenté.
- Les poids réellement obtenus sont utilisables.
- Les métriques sont calculées à partir de véritables résultats.
- L'application web démarre correctement.
- Le backend communique avec PostgreSQL.
- La caméra du MacBook peut être utilisée après autorisation macOS.
- Une photo importée peut être analysée.
- Une vidéo importée peut être analysée.
- Les résultats sont réellement annotés.
- Les équipements sont associés aux personnes.
- Les situations indéterminées sont correctement gérées.
- Les incidents sont enregistrés.
- Les statistiques proviennent de la base de données.
- Les médias annotés sont téléchargeables.
- Les rapports sont générés.
- Les modes clair et sombre fonctionnent.
- Le français et l'anglais fonctionnent.
- Les erreurs sont correctement gérées.
- Les tests critiques passent.
- Les instructions d'installation sont reproductibles.

Si une fonctionnalité ne peut pas être validée, elle doit être explicitement marquée comme non validée.

---

## 30. Instructions finales d'exécution

Tu ne dois pas te limiter à proposer du code ou à expliquer comment construire le projet.

Tu dois réellement créer les fichiers, implémenter les fonctionnalités, installer les dépendances autorisées, exécuter les commandes nécessaires et vérifier les résultats dans l'environnement disponible.

Commence par analyser le répertoire et le dataset déjà téléchargé.

Crée ensuite les documents de spécification dans `.ia/`.

Utilise `.ia/TASKS.md` comme liste de tâches principale et `.ia/PROGRESS.md` comme journal d'avancement.

Travaille phase par phase.

Après chaque phase :

1. Vérifie le code.
2. Exécute les tests disponibles.
3. Corrige les erreurs.
4. Documente les décisions.
5. Mets à jour l'avancement.
6. Passe à la phase suivante lorsque les prérequis sont satisfaits.

Ne demande pas de confirmation pour les décisions techniques ordinaires, réversibles et sans risque.

Demande une confirmation uniquement lorsqu'une action nécessite des permissions système, implique des coûts, présente un risque de perte de données ou nécessite un choix métier essentiel.

Si une commande échoue, analyse la cause, corrige le problème et réessaie de manière raisonnable.

Si une opération longue ne peut pas être terminée dans l'environnement disponible, conserve les résultats intermédiaires et fournis la commande exacte permettant de reprendre.

Ne crée pas de fonctionnalités factices pour masquer un blocage.

À la fin, produis un rapport contenant :

- Fonctionnalités implémentées.
- Architecture finale.
- Résultats d'entraînement réellement obtenus.
- Résultats des tests.
- Performances mesurées.
- Fonctionnalités non terminées.
- Limitations connues.
- Décisions techniques importantes.
- Commandes exactes pour démarrer le projet.

**Construis SafeWork AI comme un véritable produit d'ingénierie logicielle et d'intelligence artificielle, et non comme un simple prototype visuel.**

Commence maintenant par la phase 0, puis poursuis méthodiquement l'implémentation.