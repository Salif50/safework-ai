# Décisions

- Utiliser Python 3.12 explicitement. Le Python par défaut du Mac est en version 3.15.
- Préserver le ZIP d’origine. Borner les dépassements d’arrondi à l’intérieur de l’image dans la copie de travail.
- Conserver la validation officielle. Réserver 15 % de l’entraînement admissible pour un test interne, après regroupement heuristique d’empreintes visuelles et exclusion de candidats d’entraînement qui recouvrent la validation. Les noms et le manifeste ne fournissent aucun identifiant de séquence.
- Utiliser PostgreSQL 16 en conteneur Docker sur le port local `55434` pour le démarrage standard.
- Limiter les tâches lourdes à une exécution simultanée (`LOCK` partagé entre analyses et entraînements locaux) afin de préserver la mémoire GPU MPS.
- Utiliser une file bornée (`queue.Queue(maxsize=2)`) avec thread lecteur dédié pour la caméra afin d’éviter l’accumulation de latence sur le flux MJPEG.
- Les vidéos exportées sont réencodées en MP4 H.264 (`yuv420p`, `+faststart`, sans audio) pour une lecture native dans les navigateurs.
- Les indicateurs comptent les observations par image traitée ; les situations indéterminées (`UNKNOWN`, `PENDING`) sont exclues du dénominateur du taux de conformité et affichées séparément. Les identifiants ByteTrack sont strictement locaux à chaque session.
- Interface React, TypeScript strict, Vite, TanStack Query et React Router, structurée en modules (`types.ts`, `api.ts`, `components/`, `pages/`) avec graphiques SVG accessibles et thèmes CSS natifs (Clair / Sombre / Système) afin de rester légère, 100 % hors ligne et sans dépendance externe lourde.
- Persistance PostgreSQL étendue via migration Alembic `0002` pour les notifications (`notifications`), profils personnalisés (`safety_profiles`) et tâches d’entraînement (`training_jobs`). Les artefacts de modèles et d’expériences restent sur disque et sont validés (SHA-256 ou intégrité ZipFile + contrôle strict de chemin) avant chargement.
