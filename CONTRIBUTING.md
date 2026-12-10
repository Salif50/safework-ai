# Contribuer à SafeWork AI

Merci de votre intérêt pour **SafeWork AI** ! Ce document décrit les conventions, les principes techniques et éthiques ainsi que le processus à suivre pour contribuer au projet.

---

## Principes fondamentaux du projet

Toute contribution doit impérativement respecter les règles suivantes :

1. **Intégrité scientifique** : ne jamais simuler de résultats de détection, ne jamais inventer de métriques d’entraînement ni afficher de statistiques fictives dans le tableau de bord.
2. **Prudence de conformité** : un équipement non détecté ne doit **jamais** être automatiquement considéré comme absent (`NOT_VISIBLE` / `UNKNOWN` plutôt que `ABSENT`).
3. **Respect de la vie privée** : aucune reconnaissance faciale ni identification biométrique des travailleurs ne sera acceptée. Les identifiants ByteTrack restent strictement temporaires et locaux à chaque session.
4. **Exécution locale** : ne pas introduire de dépendance obligatoire vers une API d’intelligence artificielle externe.
5. **Non-certification** : ne jamais présenter SafeWork AI comme un dispositif de sécurité réglementaire certifié ; il s’agit d’une aide à la décision.
6. **Préservation des données** : ne jamais commiter d’archives volumineuses (`datasets/`, `storage/`, `experiments/`, poids `.pt`, vidéos) dans le dépôt Git.

---

## Mise en place de l’environnement de développement

1. Forkez le dépôt puis clonez votre fork :
   ```sh
   git clone https://github.com/Salif50/safework-ai.git
   cd safework-ai
   ```
2. Installez les dépendances Python 3.12 et Node.js :
   ```sh
   make setup
   make doctor
   ```
3. Démarrez PostgreSQL et appliquez les migrations Alembic :
   ```sh
   make db-up
   make migrate
   ```

---

## Flux de contribution (Git & Pull Requests)

1. Créez une branche dédiée depuis `main` :
   ```sh
   git checkout -b feat/nom-de-votre-fonctionnalite
   # ou : fix/description-du-correctif
   ```
2. Effectuez des commits atomiques et explicites (ex. `feat(backend): ...`, `fix(frontend): ...`, `test(ai): ...`, `docs: ...`).
3. Mettez à jour la documentation pertinente (`.ia/DECISIONS.md`, `.ia/API_SPECIFICATIONS.md`, `README.md`) lorsque vous ajoutez une route, un schéma de base de données ou une décision d’architecture.
4. Vérifiez **tous** les contrôles de qualité avant d’ouvrir votre Pull Request :
   ```sh
   make test                       # Tests unitaires et d’intégration Python (pytest)
   make lint                       # Vérification statique Python (ruff)
   make format                     # Formatage Python (ruff format)
   npm --prefix frontend run build # Vérification TypeScript strict + build Vite
   ```
5. Ouvrez une Pull Request claire décrivant :
   - le problème résolu ou la fonctionnalité ajoutée,
   - les vérifications réellement exécutées (distinguer les tests synthétiques des essais sur médias réels),
   - les éventuelles migrations Alembic ou variables d’environnement ajoutées.

---

## Standards de code

- **Python (`ai/`, `backend/`, `scripts/`, `tests/`)** : Python 3.12, typage explicite, conformité `ruff check` et `ruff format`, validation stricte Pydantic v2 sur les endpoints API, requêtes SQLAlchemy 2 paramétrées uniquement.
- **TypeScript / React (`frontend/`)** : TypeScript en mode strict (`tsc --noEmit`), composants modulaires dans `src/components/` et `src/pages/`, prise en charge du bilingue **FR / EN** et des thèmes **Clair / Sombre / Système**.
- **Base de données** : toute modification de schéma dans `backend/app/database.py` doit être accompagnée d’une migration Alembic versionnée dans `backend/migrations/versions/`.
- **Sécurité** : valider le type réel et la taille des médias importés, empêcher tout *path traversal*, vérifier l’intégrité des checkpoints locaux et ne jamais construire de commande shell à partir d’entrées utilisateur non validées.

---

## Signaler un bug ou proposer une amélioration

Ouvrez une issue sur GitHub en précisant :
- le système d’exploitation, l’architecture matérielle (ex. macOS Apple Silicon, Linux x86_64) et la version de Python/Node,
- les étapes exactes pour reproduire le problème,
- le comportement observé (avec logs pertinents, sans secrets) et le comportement attendu.

---

## Licence

En contribuant à ce dépôt, vous acceptez que vos contributions soient publiées sous la licence [MIT](LICENSE) du projet.
