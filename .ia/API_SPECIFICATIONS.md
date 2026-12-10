# API locale (`/api/v1`)

Schéma OpenAPI exposé sous `/openapi.json`. Origine locale vérifiée par middleware sur les requêtes mutantes.

## Système et caméra
- `GET /health`, `GET /system/status`, `GET /system/info`, `GET /system/devices`
- `GET /cameras` (énumération AVFoundation sur macOS)

## Modèles et expériences
- `GET /models`, `GET /models/active`, `GET /models/{id}`
- `POST /models/{id}/activate` (validation SHA-256 pour `evaluated` et intégrité ZipFile pour les expériences locales sous `experiments/`, persistance dans `settings`)
- `POST /models/{id}/benchmark` (benchmark local réchauffé + sauvegarde `benchmark.json`)
- `GET /models/experiments`, `GET /models/experiments/{name}/artifacts/{artifact:path}`, `GET /models/experiments/{name}/logs`

## Entraînement local
- `POST /training/jobs`, `GET /training/jobs`, `GET /training/jobs/{id}`, `POST /training/jobs/{id}/cancel`, `GET /training/jobs/{id}/metrics`

## Analyses (Direct, Image, Vidéo)
- `POST /live/sessions`, `POST /live/sessions/{id}/stop`, `POST /live/sessions/{id}/snapshot`, `GET /live/sessions/{id}/stream`, `GET /live/sessions/{id}/recording`
- `POST /analysis/images`, `GET /analysis/images/{id}`, `GET /analysis/images/{id}/result`
- `POST /analysis/videos`, `GET /analysis/videos/{id}`, `POST /analysis/videos/{id}/cancel`, `GET /analysis/videos/{id}/result`
- `GET /sessions/{id}` (détails communs + progression + incidents liés)

## Incidents et notifications
- `GET /incidents` (filtres `status`, `equipment`, `session_id`, `query`, `order`, `offset`, `limit` + en-tête `X-Total-Count`)
- `GET /incidents/{id}`, `GET /incidents/{id}/snapshot`, `PATCH /incidents/{id}`, `DELETE /incidents/{id}` (archivage contrôlé des incidents clôturés)
- `GET /notifications`, `PATCH /notifications/{id}/read`, `POST /notifications/read-all`

## Règles de sécurité et profils
- `GET /safety-rules`, `PATCH /safety-rules` (`required`, `threshold`, `confirmation_seconds`, `cooldown_seconds`, `severity`)
- `GET /safety-rules/profiles`, `POST /safety-rules/profiles`, `PATCH /safety-rules/profiles/{id}`, `DELETE /safety-rules/profiles/{id}`

## Statistiques et rapports
- `GET /analytics/overview`, `GET /analytics/incidents`, `GET /analytics/compliance`, `GET /analytics/sessions`
- `GET /reports/sessions/{id}?format=pdf|json|csv`
- `GET /reports/incidents?format=csv|pdf|json`

## WebSocket
- `WS /api/v1/ws/{id}` : événements `SESSION_STARTED`, `DETECTION_RESULT`, `ANALYSIS_PROGRESS`, `INCIDENT_CREATED`, `INCIDENT_RESOLVED`, `ANALYSIS_COMPLETED`, `SESSION_STOPPED`, `ERROR`, `HEARTBEAT`.
