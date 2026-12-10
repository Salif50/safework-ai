# Audit initial

macOS 26.7 arm64, Python 3.12.14 disponible, Python par défaut 3.15.2. Node 25.2.1, Docker CLI et FFmpeg présents. 17 Gio disponibles au début de l’audit. PyTorch et Ultralytics absents de Python 3.12. MPS et Docker restent à tester.

L’archive locale Construction-PPE contient 1 000 JPEG (800 train, 200 validation) et 14 863 boîtes. Les SHA-256 et les compteurs du manifeste concordent. Chaque image a une annotation, aucun doublon exact. 94 boîtes dépassent le cadre de plus de 1e-6. Le décodage intégral et la recherche des quasi-doublons restent à faire.

[YOLO26](https://docs.ultralytics.com/models/yolo26/) · [PyTorch MPS](https://docs.pytorch.org/docs/main/notes/mps.html)
