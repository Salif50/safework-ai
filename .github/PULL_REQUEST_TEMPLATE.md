## Résumé

<!-- Décrivez clairement le changement, le contexte et le problème résolu -->

## Type de changement

- [ ] Correction de bug (`fix`)
- [ ] Nouvelle fonctionnalité (`feat`)
- [ ] Refactorisation / organisation (`refactor`)
- [ ] Documentation (`docs`)
- [ ] Tests / CI (`test`, `ci`)

## Modules touchés

- [ ] `ai/` (moteur IA, règles de conformité, entraînement, dataset)
- [ ] `backend/` (routers FastAPI, worker, schémas, migrations)
- [ ] `frontend/` (pages React, composants, types)
- [ ] `tests/` / `scripts/` / `docs/`

## Checklist avant revue

- [ ] `make check` passe localement (`ruff check`, `pytest`, `tsc --noEmit && vite build`)
- [ ] Des tests couvrent le nouveau comportement ou la correction
- [ ] Aucun média volumineux, poids `.pt`, `.env` ou donnée personnelle n’est commité
- [ ] La documentation (`README.md`, `docs/ARCHITECTURE.md` ou `.ia/PROGRESS.md`) est à jour si nécessaire
