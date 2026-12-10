"""Pydantic request/response schemas and stream URL validation."""

from __future__ import annotations

from typing import Literal
from urllib.parse import urlsplit

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

from backend.app.config import (
    EquipmentName,
    SeverityEquipmentName,
    SeverityLevel,
    ThresholdClassName,
)
from backend.app.worker import DEFAULT_SEVERITY


class ZoneConfig(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    polygon: list[tuple[float, float]] = Field(min_length=3, max_length=16)
    required: list[EquipmentName] = Field(default_factory=list, max_length=5)
    alert_on_entry: bool = False

    @field_validator("polygon")
    @classmethod
    def check_coords(cls, points: list[tuple[float, float]]):
        cleaned = []
        for x, y in points:
            if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                raise ValueError("Les coordonnées de zone doivent être entre 0 et 1.")
            cleaned.append((float(x), float(y)))
        return cleaned


class Rules(BaseModel):
    required: list[EquipmentName] = Field(max_length=5)
    threshold: float = Field(ge=0.15, le=1)
    confirmation_seconds: float = Field(ge=0, le=60)
    cooldown_seconds: float = Field(default=10, ge=0, le=300)
    severity: dict[SeverityEquipmentName, SeverityLevel] = Field(
        default_factory=lambda: dict(DEFAULT_SEVERITY)
    )
    blur_faces: bool = False
    forklift_alerts: bool = True
    forklift_proximity_ratio: float = Field(default=0.35, ge=0.05, le=2.0)
    class_thresholds: dict[ThresholdClassName, float] = Field(default_factory=dict)
    zones: list[ZoneConfig] = Field(default_factory=list, max_length=10)

    @field_validator("class_thresholds")
    @classmethod
    def check_class_thresholds(cls, mapping: dict[str, float]):
        for key, value in mapping.items():
            if not (0.15 <= float(value) <= 1.0):
                raise ValueError(
                    f"Seuil invalide pour {key} (doit être entre 0.15 et 1.0)."
                )
        return {k: float(v) for k, v in mapping.items()}


class ProfilePayload(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=400)
    config: Rules


class AnnotationOptions(BaseModel):
    boxes: bool = True
    scores: bool = True
    classes: bool = True
    tracking: bool = True
    equipment: bool = True
    compliance: bool = True
    blur_faces: bool = False


class Camera(BaseModel):
    camera: int = Field(default=0, ge=0, le=15)
    rtsp_url: str | None = Field(default=None, max_length=500)
    name: str | None = Field(default=None, max_length=120)
    record: bool = False
    threshold: float | None = Field(default=None, ge=0.15, le=1)
    imgsz: Literal[320, 480, 640, 800, 960] = 640
    frame_skip: int = Field(default=1, ge=1, le=10)
    blur_faces: bool | None = None
    forklift_alerts: bool | None = None
    language: Literal["fr", "en"] = "fr"
    annotation: AnnotationOptions = Field(default_factory=AnnotationOptions)


class ActiveLearningExportRequest(BaseModel):
    statuses: list[
        Literal["FALSE_POSITIVE", "RESOLVED", "ACKNOWLEDGED", "OPEN"]
    ] = Field(default_factory=lambda: ["FALSE_POSITIVE", "RESOLVED", "ACKNOWLEDGED"])


class IncidentUpdate(BaseModel):
    status: Literal["OPEN", "ACKNOWLEDGED", "RESOLVED", "FALSE_POSITIVE"]
    comment: str = Field(default="", max_length=2000)


class TrainingRequest(BaseModel):
    epochs: int = Field(default=20, ge=1, le=200)
    imgsz: Literal[320, 480, 640, 800] = 640
    batch: int = Field(default=8, ge=1, le=32)
    patience: int = Field(default=20, ge=1, le=100)
    device: Literal["auto", "mps", "cpu", "0"] = "auto"
    smoke: bool = False


def validate_stream_url(raw_url: str) -> tuple[str, str]:
    """Validate an IP/RTSP stream URL and return (url, masked_display_label)."""
    cleaned = raw_url.strip()
    if any(ch in cleaned for ch in ("\r", "\n", "\x00", " ")):
        raise HTTPException(422, "URL de flux RTSP/IP invalide.")
    parts = urlsplit(cleaned)
    if (
        parts.scheme.lower() not in {"rtsp", "rtsps", "http", "https"}
        or not parts.hostname
    ):
        raise HTTPException(
            422,
            "Seuls les flux rtsp://, rtsps://, http:// ou https:// avec hôte valide sont acceptés.",
        )
    host = parts.hostname + (f":{parts.port}" if parts.port else "")
    masked = f"{parts.scheme.lower()}://{host}{parts.path or ''}"
    return cleaned, masked
