# Politique de sécurité — SafeWork AI

## Modèle de sécurité local-first

SafeWork AI est conçu pour fonctionner **100 % en local** (`127.0.0.1`) sans envoi d’images ou de vidéos de travailleurs vers des services cloud ou API externes :

- Protection contre les requêtes cross-origin (`TrustedHostMiddleware` + vérification d’en-tête `Origin` local).
- Validation stricte des fichiers importés (extensions, taille maximale, vérification Pillow contre les bombes de décompression).
- Validation des flux IP/RTSP (schémas autorisés `rtsp://`, `rtsps://`, `http://`, `https://` uniquement ; rejet des URL `file://` ; masquage des identifiants dans les journaux et noms de sessions).
- Vérification d’intégrité SHA-256 et contrôle `ZipFile` avant chargement de tout checkpoint local.
- Option de floutage RGPD des visages (`blur_faces`) appliquée localement.

## Signaler une vulnérabilité

Si vous découvrez une faille de sécurité, **n’ouvrez pas d’issue publique**.

1. Utilisez l’onglet **Security → Advisories → Report a vulnerability** sur le dépôt GitHub [`Salif50/safework-ai`](https://github.com/Salif50/safework-ai/security).
2. Décrivez clairement :
   - le composant concerné (`ai/`, `backend/`, `frontend/`, `scripts/`) ;
   - les étapes minimales de reproduction ;
   - l’impact potentiel et toute piste de correctif.

Nous accusons réception sous 72 heures et coordonnons la publication d’un correctif avant toute divulgation publique.
