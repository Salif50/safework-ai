# Tâches

- [x] Audit, documents d’architecture, dépôt Git initialisé
- [x] Décoder les images et préparer les partitions, générer les figures
- [x] Obtenir et vérifier les poids officiels, vérifier MPS et réussir le smoke test
- [x] Lancer l’entraînement complet et conserver les checkpoints
- [x] Attendre le checkpoint final et vérifier l’évaluation du test réservé (`20261210T205043.663014Z` publié en `storage/models/best.pt` avec SHA-256)
- [x] Tester les règles EPI, le filtre temporel, le détecteur YOLO et ByteTrack (18 scénarios synthétiques + tests API)
- [x] Implémenter le backend, les migrations (`0001` et `0002`), PostgreSQL Docker et le frontend modulaire
- [x] Vérifier image, vidéo technique, caméra physique, MJPEG, WebSocket et exports (PDF/CSV/JSON)
- [x] Vérifier le traitement des médias corrompus et l’annulation
- [x] Finaliser les opérations de gestion et activation des modèles depuis l’interface, les notifications persistantes, les profils personnalisés, les contrôles avancés d’inférence, le tableau d’analytique dédié et le lanceur d’entraînement local
- [ ] Mesurer les fausses alertes et violations manquées sur des séquences vidéo de terrain annotées au niveau incident (non présentes dans l’archive statique Construction-PPE)
