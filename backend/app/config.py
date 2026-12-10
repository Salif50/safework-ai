"""Shared configuration, constants, and runtime accessors for SafeWork AI backend."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Literal

from backend.app import database, worker

EquipmentName = Literal["helmet", "vest", "gloves", "boots", "goggles"]
SeverityEquipmentName = Literal[
    "helmet",
    "vest",
    "gloves",
    "boots",
    "goggles",
    "forklift_proximity",
    "zone_intrusion",
]
ThresholdClassName = Literal[
    "person",
    "helmet",
    "vest",
    "gloves",
    "boots",
    "goggles",
    "no_helmet",
    "no_vest",
    "no_gloves",
    "no_boots",
    "no_goggles",
    "forklift",
]
SeverityLevel = Literal["INFO", "WARNING", "CRITICAL"]

MAX_BYTES = int(os.getenv("SAFEWORK_MAX_UPLOAD_BYTES", str(256 * 1024**2)))
ACTIVE_LEARNING_ROOT = Path(
    os.getenv("SAFEWORK_ACTIVE_LEARNING", "storage/active_learning")
).resolve()

TYPES = {
    "image": {".jpg", ".jpeg", ".png", ".webp"},
    "video": {".mp4", ".mov", ".avi", ".mkv"},
}

DEFAULT_RULES = {
    "required": ["helmet", "vest"],
    "threshold": 0.45,
    "confirmation_seconds": 3,
    "cooldown_seconds": 10,
    "severity": dict(worker.DEFAULT_SEVERITY),
    "blur_faces": False,
    "forklift_alerts": True,
    "forklift_proximity_ratio": 0.35,
    "class_thresholds": {
        "gloves": 0.30,
        "no_gloves": 0.32,
        "boots": 0.30,
        "no_boots": 0.32,
        "goggles": 0.28,
        "no_goggles": 0.30,
    },
    "zones": [],
}

BUILTIN_PROFILES = {
    "construction": {
        "name": "Standard Construction",
        "description": "Casque et gilet obligatoires sur chantier.",
        "required": ["helmet", "vest"],
    },
    "mining": {
        "name": "Mining",
        "description": "Protection intégrale pour sites miniers.",
        "required": ["helmet", "vest", "boots", "goggles", "gloves"],
    },
    "warehouse": {
        "name": "Warehouse",
        "description": "Gilet haute visibilité et chaussures de sécurité en entrepôt.",
        "required": ["vest", "boots"],
    },
    "manufacturing": {
        "name": "Manufacturing",
        "description": "Lunettes, gants et chaussures en zone manufacturière.",
        "required": ["goggles", "boots", "gloves"],
    },
}

MODEL_ID_PATTERN = re.compile(r"^[a-zA-Z0-9._-]{1,100}$")
EXPORT_ID_PATTERN = re.compile(r"^al-\d{8}T\d{6}Z$")

ALLOWED_ARTIFACTS = {
    "results.png",
    "results.csv",
    "confusion_matrix.png",
    "confusion_matrix_normalized.png",
    "BoxPR_curve.png",
    "BoxF1_curve.png",
    "BoxP_curve.png",
    "BoxR_curve.png",
    "benchmark.json",
    "metrics.json",
    "experiment_report.md",
    "training_config.yaml",
    "test-evaluation/metrics.json",
    "test-evaluation/report.md",
    "test-evaluation/confusion_matrix.png",
    "test-evaluation/confusion_matrix_normalized.png",
    "test-evaluation/BoxPR_curve.png",
    "test-evaluation/BoxF1_curve.png",
}


def local_origin(origin: str | None, host: str) -> bool:
    return origin is None or bool(
        host and origin in {f"http://{host}", f"https://{host}"}
    )


def db_transaction():
    """Return the active SQLAlchemy transaction context (respects test overrides)."""
    return database.transaction()


def storage_dir() -> Path:
    """Return the active local session storage directory (respects test overrides)."""
    return worker.STORAGE


def active_learning_dir() -> Path:
    """Return the Active Learning export root (respects main.ACTIVE_LEARNING_ROOT overrides)."""
    from backend.app import main as main_mod

    return main_mod.ACTIVE_LEARNING_ROOT
