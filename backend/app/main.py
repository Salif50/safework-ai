import asyncio
import csv
import io
import json
import logging
import math
import os
import platform
import re
import shutil
import subprocess
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4
from xml.sax.saxutils import escape
from zipfile import BadZipFile, ZipFile

import yaml
from fastapi import (
    APIRouter,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from PIL import UnidentifiedImageError
from PIL.Image import DecompressionBombError
from PIL.Image import open as open_image
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ai.datasets.active_learning import (
    export_active_learning_bundle,
    list_active_learning_exports,
)
from ai.inference.detector import Detector
from ai.training.publish import DIRECTORY, MANIFEST_NAME, WEIGHTS_NAME, checksum
from ai.training.runtime import select_device
from backend.app.database import (
    Analysis,
    Incident,
    Notification,
    SafetyProfile,
    Setting,
    TrainingJob,
    now,
    transaction,
)
from backend.app.worker import (
    DEFAULT_SEVERITY,
    EXPERIMENTS,
    LOCK,
    POOL,
    STORAGE,
    Job,
    cancel_training_job,
    change_model,
    create_notification,
    detector_metadata,
    initialize_model,
    jobs,
    parse_results_csv,
    process,
    restore_saved_model,
    selection,
    start_training_job,
    training_runners,
)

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
ACTIVE_LEARNING_ROOT = Path(
    os.getenv("SAFEWORK_ACTIVE_LEARNING", "storage/active_learning")
).resolve()
EXPORT_ID_PATTERN = re.compile(r"^al-\d{8}T\d{6}Z$")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await asyncio.to_thread(restore_saved_model)
    weights, _ = selection()
    if weights.is_file():
        try:
            await asyncio.to_thread(initialize_model)
        except Exception:
            logging.getLogger(__name__).exception(
                "Failed to load configured checkpoint"
            )
    yield
    with LOCK:
        active = tuple(jobs.values())
        running_train = tuple(training_runners.keys())
    for job in active:
        job.stop.set()
    for job in active:
        await asyncio.to_thread(job.finished.wait, 15)
    for train_id in running_train:
        await asyncio.to_thread(cancel_training_job, train_id)


app = FastAPI(title="SafeWork AI", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["127.0.0.1", "localhost", "[::1]", "testserver"],
)
api = APIRouter(prefix="/api/v1")
MAX_BYTES = int(os.getenv("SAFEWORK_MAX_UPLOAD_BYTES", str(256 * 1024**2)))
TYPES = {
    "image": {".jpg", ".jpeg", ".png", ".webp"},
    "video": {".mp4", ".mov", ".avi", ".mkv"},
}
DEFAULT = {
    "required": ["helmet", "vest"],
    "threshold": 0.5,
    "confirmation_seconds": 3,
    "cooldown_seconds": 10,
    "severity": dict(DEFAULT_SEVERITY),
    "blur_faces": False,
    "forklift_alerts": True,
    "forklift_proximity_ratio": 0.35,
    "class_thresholds": {},
    "zones": [],
}
MODEL_ID_PATTERN = re.compile(r"^[a-zA-Z0-9._-]{1,100}$")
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


@app.middleware("http")
async def protect_local_requests(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"} and not local_origin(
        request.headers.get("origin"), request.headers.get("host", "")
    ):
        return JSONResponse(
            {"detail": "Origine de requête non autorisée."}, status_code=403
        )
    if request.method == "POST" and request.url.path in {
        "/api/v1/analysis/images",
        "/api/v1/analysis/images/batch",
        "/api/v1/analysis/videos",
    }:
        length = request.headers.get("content-length")
        if length is None or not length.isdecimal():
            return JSONResponse(
                {"detail": "Longueur de fichier requise."}, status_code=411
            )
        limit = (
            MAX_BYTES * 4
            if request.url.path == "/api/v1/analysis/images/batch"
            else MAX_BYTES
        )
        if int(length) > limit + 1024 * 1024:
            return JSONResponse({"detail": "Fichier trop volumineux."}, status_code=413)
    return await call_next(request)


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
    annotation: AnnotationOptions = Field(default_factory=AnnotationOptions)


class ActiveLearningExportRequest(BaseModel):
    statuses: list[
        Literal["FALSE_POSITIVE", "RESOLVED", "ACKNOWLEDGED", "OPEN"]
    ] = Field(default_factory=lambda: ["FALSE_POSITIVE", "RESOLVED", "ACKNOWLEDGED"])


def _validate_stream_url(raw_url: str) -> tuple[str, str]:
    """Validate an IP/RTSP stream URL and return (url, masked_display_label)."""
    cleaned = raw_url.strip()
    if any(ch in cleaned for ch in ("\r", "\n", "\x00", " ")):
        raise HTTPException(422, "URL de flux RTSP/IP invalide.")
    parts = urlsplit(cleaned)
    if parts.scheme.lower() not in {"rtsp", "rtsps", "http", "https"} or not parts.hostname:
        raise HTTPException(
            422,
            "Seuls les flux rtsp://, rtsps://, http:// ou https:// avec hôte valide sont acceptés.",
        )
    host = parts.hostname + (f":{parts.port}" if parts.port else "")
    masked = f"{parts.scheme.lower()}://{host}{parts.path or ''}"
    return cleaned, masked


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


@app.exception_handler(OperationalError)
async def unavailable(request, error):
    return JSONResponse({"detail": "PostgreSQL indisponible."}, status_code=503)


def _read_json_safe(path: Path) -> dict | None:
    if not path.is_file() or path.is_symlink():
        return None
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _numeric_metrics(data: dict | None) -> dict[str, float]:
    if not data:
        return {}
    values = data.get("metrics", data)
    if not isinstance(values, dict):
        return {}
    return {
        key: float(value)
        for key, value in values.items()
        if isinstance(value, (int, float)) and math.isfinite(value)
    }


def _experiment_summary(directory: Path) -> dict:
    checkpoint = (directory / "weights" / "best.pt").is_file()
    metrics = _numeric_metrics(_read_json_safe(directory / "metrics.json"))
    rows = parse_results_csv(directory)
    if not metrics and rows:
        metrics = {
            name: value
            for name, value in rows[-1].items()
            if name.startswith("metrics/") or name == "epoch"
        }
    test_eval = _read_json_safe(directory / "test-evaluation" / "metrics.json")
    benchmark = _read_json_safe(directory / "benchmark.json")
    config = {}
    config_file = directory / "training_config.yaml"
    if config_file.is_file() and not config_file.is_symlink():
        try:
            loaded = yaml.safe_load(config_file.read_text())
            if isinstance(loaded, dict):
                config = loaded
        except (OSError, yaml.YAMLError):
            pass

    artifacts = [
        name for name in sorted(ALLOWED_ARTIFACTS) if (directory / name).is_file()
    ]
    weights_path = directory / "weights" / "best.pt"
    created_at = datetime.fromtimestamp(directory.stat().st_mtime, tz=UTC).isoformat()
    return {
        "name": directory.name,
        "created_at": created_at,
        "checkpoint": checkpoint,
        "bytes": weights_path.stat().st_size if checkpoint else None,
        "epochs_completed": len(rows),
        "metrics": metrics,
        "test_metrics": _numeric_metrics(test_eval),
        "test_classes": (test_eval or {}).get("classes", {}),
        "test_speed_ms": (test_eval or {}).get("speed_ms"),
        "benchmark": benchmark,
        "config": config,
        "artifacts": artifacts,
        "is_smoke": directory.name.startswith("smoke-"),
    }


def _resolve_trusted_model(model_id: str) -> tuple[Path, str, dict]:
    """Resolve a validated local model ID to (weights_path, stage, metadata)."""
    if model_id == "evaluated":
        path = (DIRECTORY / WEIGHTS_NAME).resolve()
        marker = DIRECTORY / MANIFEST_NAME
        if not path.is_file() or not marker.is_file():
            raise HTTPException(404, "Aucun checkpoint évalué disponible.")
        metadata = _read_json_safe(marker)
        if not metadata or not metadata.get("sha256"):
            raise HTTPException(422, "Manifeste de checkpoint invalide.")
        if checksum(path) != metadata["sha256"]:
            raise HTTPException(
                422, "Contrôle d’intégrité SHA-256 échoué pour le checkpoint évalué."
            )
        return path, "evaluated", metadata

    if not MODEL_ID_PATTERN.match(model_id):
        raise HTTPException(400, "Identifiant de modèle invalide.")
    directory = (EXPERIMENTS / model_id).resolve()
    if (
        directory.parent != EXPERIMENTS
        or directory.is_symlink()
        or not directory.is_dir()
    ):
        raise HTTPException(404, "Modèle local introuvable.")
    weights = directory / "weights" / "best.pt"
    if weights.is_symlink() or not weights.is_file():
        raise HTTPException(404, "Fichier de poids introuvable pour cette expérience.")
    try:
        with ZipFile(weights) as archive:
            if archive.testzip() is not None:
                raise HTTPException(422, "Archive de poids corrompue.")
    except BadZipFile:
        raise HTTPException(422, "Format de checkpoint invalide.") from None
    has_test = (directory / "test-evaluation" / "metrics.json").is_file()
    stage = (
        "smoke"
        if model_id.startswith("smoke-")
        else ("evaluated" if has_test else "provisional")
    )
    return weights, stage, {"experiment": model_id}


def _active_model_payload() -> dict | None:
    weights, stage = selection()
    if not weights.is_file():
        return None
    meta = detector_metadata()
    experiment = None
    metrics = {}
    test_metrics = {}
    sha = None
    manifest = _read_json_safe(DIRECTORY / MANIFEST_NAME)
    if (
        weights.resolve() == (DIRECTORY / WEIGHTS_NAME).resolve()
        and manifest
    ):
        experiment = manifest.get("experiment")
        test_metrics = _numeric_metrics(manifest)
        sha = manifest.get("sha256")
    elif weights.resolve().is_relative_to(EXPERIMENTS):
        experiment = weights.resolve().parents[1].name
        summary = _experiment_summary(weights.resolve().parents[1])
        metrics = summary["metrics"]
        test_metrics = summary["test_metrics"]
    return {
        "id": "evaluated"
        if stage == "evaluated"
        and weights.resolve() == (DIRECTORY / WEIGHTS_NAME).resolve()
        else (experiment or "current"),
        "name": weights.name,
        "bytes": weights.stat().st_size,
        "stage": stage,
        "experiment": experiment,
        "dataset": "Construction-PPE",
        "device": meta.get("device") or select_device(os.getenv("SAFEWORK_DEVICE", "auto")),
        "classes": meta.get("classes", []),
        "image_size": meta.get("image_size", 640),
        "metrics": metrics,
        "test_metrics": test_metrics,
        "sha256": sha,
        "updated_at": datetime.fromtimestamp(weights.stat().st_mtime, tz=UTC).isoformat(),
    }


@api.get("/system/status")
@api.get("/health")
def health():
    try:
        with transaction() as db:
            db.execute(text("select 1"))
        database = True
    except OperationalError:
        database = False
    weights, stage = selection()
    meta = detector_metadata()
    return {
        "database": database,
        "weights_available": weights.is_file(),
        "model": weights.name if weights.is_file() else None,
        "stage": stage if weights.is_file() else None,
        "device": meta.get("device")
        or select_device(os.getenv("SAFEWORK_DEVICE", "auto")),
        "active_jobs": len(jobs),
        "active_training": len(training_runners),
    }


@api.get("/system/info")
def system_info():
    return {
        "system": platform.system(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "retention_days": int(os.getenv("SAFEWORK_RETENTION_DAYS", "30")),
        "max_upload_mb": round(MAX_BYTES / (1024 * 1024)),
    }


@api.get("/system/devices")
def devices():
    import torch

    return {
        "mps": torch.backends.mps.is_available(),
        "cuda": torch.cuda.is_available(),
        "selected": select_device(os.getenv("SAFEWORK_DEVICE", "auto")),
    }


@api.get("/cameras")
def cameras():
    if platform.system() != "Darwin":
        return []
    try:
        call = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-f",
                "avfoundation",
                "-list_devices",
                "true",
                "-i",
                "",
            ],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    video = call.stderr.partition("AVFoundation video devices:")[2].partition(
        "AVFoundation audio devices:"
    )[0]
    found = []
    for line in video.splitlines():
        match = re.search(r"\] \[(\d+)\] (.+)", line)
        if match:
            index, label = match.groups()
            name = label.partition("[uid:")[0].strip()
            if not name.casefold().startswith("capture screen"):
                found.append({"index": int(index), "name": name})
    return found


@api.get("/models/active")
def active_model():
    return _active_model_payload()


@api.get("/models/experiments")
def experiments():
    if not EXPERIMENTS.is_dir():
        return []
    items = []
    for directory in EXPERIMENTS.glob("*"):
        if not directory.is_dir() or directory.is_symlink():
            continue
        if directory.name == "dataset-audit":
            continue
        items.append(_experiment_summary(directory))
    items.sort(
        key=lambda item: (not item["is_smoke"], item["created_at"]),
        reverse=True,
    )
    return items[:100]


@api.get("/models/experiments/{name}/artifacts/{artifact:path}")
def experiment_artifact(
    name: Annotated[str, Field(pattern=r"^[a-zA-Z0-9._-]{1,100}$")],
    artifact: str,
):
    if artifact not in ALLOWED_ARTIFACTS:
        raise HTTPException(404, "Artefact non autorisé ou indisponible.")
    directory = (EXPERIMENTS / name).resolve()
    path = (directory / artifact).resolve()
    if (
        directory.parent != EXPERIMENTS
        or directory.is_symlink()
        or path.is_symlink()
        or not path.is_relative_to(directory)
        or not path.is_file()
    ):
        raise HTTPException(404, "Artefact indisponible.")
    return FileResponse(path)


@api.get("/models/experiments/{name}/logs")
def experiment_logs(
    name: Annotated[str, Field(pattern=r"^[a-zA-Z0-9._-]{1,100}$")],
    tail: int = Query(default=120, ge=10, le=500),
):
    directory = (EXPERIMENTS / name).resolve()
    if directory.parent != EXPERIMENTS or not directory.is_dir():
        raise HTTPException(404, "Expérience introuvable.")
    log_path = None
    with transaction() as db:
        job = db.scalar(
            select(TrainingJob)
            .where(TrainingJob.experiment == name)
            .order_by(TrainingJob.created_at.desc())
        )
        if job and job.log_path and Path(job.log_path).is_file():
            log_path = Path(job.log_path)
    if log_path is None:
        fallback = Path("storage/train-full.log")
        if fallback.is_file() and not name.startswith("smoke-"):
            log_path = fallback
    if log_path is None:
        return {"experiment": name, "lines": []}
    raw = log_path.read_text(errors="replace")
    cleaned = [line.split("\r")[-1] for line in raw.splitlines() if line.strip()]
    return {"experiment": name, "lines": cleaned[-tail:]}


@api.get("/models")
def models():
    active_weights, _ = selection()
    active_resolved = active_weights.resolve() if active_weights.is_file() else None
    options = []
    seen_paths: set[Path] = set()

    evaluated_path = (DIRECTORY / WEIGHTS_NAME).resolve()
    marker = DIRECTORY / MANIFEST_NAME
    if evaluated_path.is_file() and marker.is_file():
        manifest = _read_json_safe(marker) or {}
        exp_name = manifest.get("experiment")
        exp_summary = (
            _experiment_summary(EXPERIMENTS / exp_name)
            if exp_name and (EXPERIMENTS / exp_name).is_dir()
            else None
        )
        options.append(
            {
                "id": "evaluated",
                "name": evaluated_path.name,
                "stage": "evaluated",
                "experiment": exp_name,
                "dataset": "Construction-PPE",
                "bytes": evaluated_path.stat().st_size,
                "active": active_resolved == evaluated_path,
                "sha256": manifest.get("sha256"),
                "metrics": (exp_summary or {}).get("metrics", {}),
                "test_metrics": _numeric_metrics(manifest),
                "benchmark": (exp_summary or {}).get("benchmark"),
                "created_at": datetime.fromtimestamp(
                    evaluated_path.stat().st_mtime, tz=UTC
                ).isoformat(),
            }
        )
        seen_paths.add(evaluated_path)

    if EXPERIMENTS.is_dir():
        for directory in sorted(EXPERIMENTS.glob("*"), reverse=True):
            if (
                not directory.is_dir()
                or directory.is_symlink()
                or directory.name == "dataset-audit"
            ):
                continue
            weights_file = (directory / "weights" / "best.pt").resolve()
            if not weights_file.is_file() or weights_file.is_symlink():
                continue
            summary = _experiment_summary(directory)
            stage = (
                "smoke"
                if summary["is_smoke"]
                else ("evaluated" if summary["test_metrics"] else "provisional")
            )
            options.append(
                {
                    "id": directory.name,
                    "name": f"{directory.name}/best.pt",
                    "stage": stage,
                    "experiment": directory.name,
                    "dataset": "Construction-PPE",
                    "bytes": summary["bytes"],
                    "active": active_resolved == weights_file,
                    "metrics": summary["metrics"],
                    "test_metrics": summary["test_metrics"],
                    "benchmark": summary["benchmark"],
                    "created_at": summary["created_at"],
                }
            )
            seen_paths.add(weights_file)

    if active_resolved and active_resolved not in seen_paths:
        active = _active_model_payload()
        if active:
            options.insert(0, {**active, "id": "current", "active": True})
    return options


@api.get("/models/{model_id}")
def model_detail(model_id: str):
    if model_id == "current":
        active = _active_model_payload()
        if active is None:
            raise HTTPException(404, "Aucun modèle actif.")
        return active
    weights, stage, meta = _resolve_trusted_model(model_id)
    exp_name = meta.get("experiment")
    summary = (
        _experiment_summary(EXPERIMENTS / exp_name)
        if exp_name and (EXPERIMENTS / exp_name).is_dir()
        else {}
    )
    active_weights, _ = selection()
    return {
        "id": model_id,
        "name": weights.name,
        "stage": stage,
        "experiment": exp_name,
        "dataset": "Construction-PPE",
        "bytes": weights.stat().st_size,
        "active": active_weights.is_file() and active_weights.resolve() == weights.resolve(),
        "sha256": meta.get("sha256"),
        **summary,
    }


@api.post("/models/{model_id}/activate")
def activate_model(model_id: str):
    path, stage, meta = _resolve_trusted_model(model_id)
    with LOCK:
        if jobs or training_runners:
            raise HTTPException(
                409, "Une analyse ou un entraînement est déjà en cours."
            )
        try:
            change_model(path, stage)
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(
                422, "Impossible de charger et valider ce checkpoint local."
            ) from None
        with transaction() as db:
            db.merge(
                Setting(
                    key="active_model",
                    value={
                        "id": model_id,
                        "path": str(path),
                        "stage": stage,
                        "experiment": meta.get("experiment"),
                        "activated_at": now().isoformat(),
                    },
                )
            )
    create_notification(
        kind="MODEL_ACTIVATED",
        severity="INFO",
        title="Modèle IA activé",
        message=f"Checkpoint {path.name} ({stage}) activé pour l’inférence locale.",
    )
    return _active_model_payload()


@api.post("/models/{model_id}/benchmark")
def benchmark_model(
    model_id: str, runs: int = Query(default=15, ge=5, le=50)
):
    import cv2

    weights, _, meta = _resolve_trusted_model(model_id)
    dataset_root = Path("resources/datasets/construction-ppe")
    images = (
        sorted(dataset_root.rglob("*.jpg"))
        if dataset_root.is_dir()
        else []
    )
    if not images:
        raise HTTPException(404, "Aucune image locale de test disponible pour le benchmark.")
    frame = cv2.imread(str(images[0]))
    if frame is None:
        raise HTTPException(422, "Image de benchmark illisible.")
    with LOCK:
        if jobs or training_runners:
            raise HTTPException(409, "Une tâche lourde est déjà en cours.")
        bench_detector = Detector(weights, device=os.getenv("SAFEWORK_DEVICE", "auto"))
        for _ in range(3):
            bench_detector.predict(frame)
        latencies = sorted(
            bench_detector.predict(frame).latency_ms for _ in range(runs)
        )
    report = {
        "device": bench_detector.device,
        "image": images[0].name,
        "iterations": runs,
        "median_ms": median(latencies),
        "p95_ms": latencies[(95 * len(latencies) - 1) // 100],
        "mean_fps": len(latencies) * 1000 / sum(latencies),
        "measured_at": now().isoformat(),
    }
    exp_name = meta.get("experiment")
    if exp_name and (EXPERIMENTS / exp_name).is_dir():
        (EXPERIMENTS / exp_name / "benchmark.json").write_text(
            json.dumps(report, indent=2) + "\n"
        )
    return report


@api.post("/training/jobs", status_code=202)
def create_training_job(payload: TrainingRequest):
    try:
        job_id = start_training_job(payload.model_dump())
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from None
    return {"id": job_id, "status": "RUNNING"}


@api.get("/training/jobs")
def list_training_jobs():
    with transaction() as db:
        rows = db.scalars(
            select(TrainingJob).order_by(TrainingJob.created_at.desc()).limit(50)
        ).all()
    results = []
    for row in rows:
        item = jsonable_encoder(row)
        runner = training_runners.get(row.id)
        exp_name = row.experiment
        if runner and not exp_name and EXPERIMENTS.is_dir():
            created = [
                d.name
                for d in EXPERIMENTS.iterdir()
                if d.is_dir() and d.name not in runner.before_dirs
            ]
            if created:
                exp_name = max(created)
                runner.experiment_name = exp_name
        item["experiment"] = exp_name
        if exp_name and (EXPERIMENTS / exp_name).is_dir():
            history = parse_results_csv(EXPERIMENTS / exp_name)
            item["epochs_completed"] = len(history)
            item["latest_metrics"] = history[-1] if history else {}
        else:
            item["epochs_completed"] = 0
            item["latest_metrics"] = {}
        results.append(item)
    return results


@api.get("/training/jobs/{job_id}")
def get_training_job(job_id: UUID):
    with transaction() as db:
        row = db.get(TrainingJob, job_id)
        if row is None:
            raise HTTPException(404, "Tâche d’entraînement introuvable.")
        item = jsonable_encoder(row)
    runner = training_runners.get(job_id)
    exp_name = row.experiment or (runner.experiment_name if runner else None)
    item["experiment"] = exp_name
    if exp_name and (EXPERIMENTS / exp_name).is_dir():
        history = parse_results_csv(EXPERIMENTS / exp_name)
        item["epochs_completed"] = len(history)
        item["latest_metrics"] = history[-1] if history else {}
    if row.log_path and Path(row.log_path).is_file():
        raw = Path(row.log_path).read_text(errors="replace")
        item["logs"] = [
            line.split("\r")[-1] for line in raw.splitlines() if line.strip()
        ][-80:]
    else:
        item["logs"] = []
    return item


@api.post("/training/jobs/{job_id}/cancel")
def stop_training_job(job_id: UUID):
    if not cancel_training_job(job_id):
        raise HTTPException(409, "Entraînement inactif ou déjà terminé.")
    return {"status": "CANCELLING"}


@api.get("/training/jobs/{job_id}/metrics")
def training_job_metrics(job_id: UUID):
    with transaction() as db:
        row = db.get(TrainingJob, job_id)
        if row is None:
            raise HTTPException(404, "Tâche d’entraînement introuvable.")
    runner = training_runners.get(job_id)
    exp_name = row.experiment or (runner.experiment_name if runner else None)
    history = (
        parse_results_csv(EXPERIMENTS / exp_name)
        if exp_name and (EXPERIMENTS / exp_name).is_dir()
        else []
    )
    return {
        "id": str(job_id),
        "experiment": exp_name,
        "status": row.status,
        "final_metrics": row.metrics,
        "history": history,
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


@api.get("/safety-rules/profiles")
def profiles():
    builtin = {
        key: {**DEFAULT, "required": item["required"], "label": item["name"], "description": item["description"], "builtin": True}
        for key, item in BUILTIN_PROFILES.items()
    }
    with transaction() as db:
        custom_rows = db.scalars(
            select(SafetyProfile).order_by(SafetyProfile.created_at.asc())
        ).all()
    for row in custom_rows:
        builtin[str(row.id)] = {
            **DEFAULT,
            **row.config,
            "id": str(row.id),
            "label": row.name,
            "description": row.description,
            "builtin": False,
        }
    return builtin


@api.post("/safety-rules/profiles", status_code=201)
def create_profile(payload: ProfilePayload):
    config = payload.config.model_dump()
    config["required"] = list(dict.fromkeys(config["required"]))
    profile = SafetyProfile(
        id=uuid4(),
        name=payload.name.strip(),
        description=payload.description.strip(),
        config=config,
    )
    try:
        with transaction() as db:
            db.add(profile)
    except IntegrityError:
        raise HTTPException(409, "Un profil portant ce nom existe déjà.") from None
    return jsonable_encoder(profile)


@api.patch("/safety-rules/profiles/{profile_id}")
def update_profile(profile_id: UUID, payload: ProfilePayload):
    config = payload.config.model_dump()
    config["required"] = list(dict.fromkeys(config["required"]))
    try:
        with transaction() as db:
            record = db.get(SafetyProfile, profile_id, with_for_update=True)
            if record is None:
                raise HTTPException(404, "Profil introuvable.")
            record.name = payload.name.strip()
            record.description = payload.description.strip()
            record.config = config
            record.updated_at = now()
            return jsonable_encoder(record)
    except IntegrityError:
        raise HTTPException(409, "Un profil portant ce nom existe déjà.") from None


@api.delete("/safety-rules/profiles/{profile_id}", status_code=204)
def delete_profile(profile_id: UUID):
    with transaction() as db:
        record = db.get(SafetyProfile, profile_id, with_for_update=True)
        if record is None:
            raise HTTPException(404, "Profil introuvable.")
        db.delete(record)


@api.get("/safety-rules")
def get_rules():
    with transaction() as db:
        record = db.get(Setting, "rules")
        return {**DEFAULT, **(record.value if record else {})}


@api.patch("/safety-rules")
def save_rules(data: Rules):
    value = data.model_dump()
    value["required"] = list(dict.fromkeys(value["required"]))
    with transaction() as db:
        db.merge(Setting(key="rules", value=value))
    return value


def start(
    identifier,
    source,
    name,
    origin,
    *,
    record=False,
    annotation=None,
    threshold=None,
    imgsz=640,
    frame_skip=1,
    blur_faces: bool | None = None,
    forklift_alerts: bool | None = None,
    allow_queue: bool = False,
):
    with LOCK:
        if training_runners:
            raise HTTPException(409, "Un entraînement local est déjà en cours.")
        if allow_queue:
            if any(j.source != "image" for j in jobs.values()):
                raise HTTPException(
                    409, "Une session vidéo ou caméra est déjà en cours."
                )
        elif jobs:
            raise HTTPException(
                409, "Une analyse ou un entraînement est déjà en cours."
            )
        weights, _ = selection()
        rules = {
            **get_rules(),
            "record": record,
            "annotation": annotation,
            "imgsz": imgsz,
            "frame_skip": frame_skip,
        }
        if threshold is not None:
            rules["threshold"] = threshold
        if blur_faces is not None:
            rules["blur_faces"] = blur_faces
        if forklift_alerts is not None:
            rules["forklift_alerts"] = forklift_alerts
        with transaction() as db:
            db.add(
                Analysis(
                    id=identifier,
                    source=source,
                    status="RUNNING",
                    config=rules,
                    name=name,
                    model=weights.name,
                )
            )
        job = Job(identifier, source)
        jobs[identifier] = job
        POOL.submit(process, job, origin, rules)
    return {"id": identifier, "status": "RUNNING", "name": name}


def require_model():
    weights, _ = selection()
    if not weights.is_file():
        raise HTTPException(503, "Modèle EPI indisponible.")


def _parse_annotation_override(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return AnnotationOptions.model_validate(parsed).model_dump()
    except (ValueError, TypeError):
        raise HTTPException(422, "Options d’annotation invalides.") from None


def upload(
    source: str,
    file: UploadFile,
    *,
    threshold: float | None = None,
    imgsz: int = 640,
    frame_skip: int = 1,
    annotation: dict | None = None,
    blur_faces: bool | None = None,
    allow_queue: bool = False,
):
    require_model()
    name = Path(file.filename or "media").name
    extension = Path(name).suffix.lower()
    if extension not in TYPES[source]:
        raise HTTPException(415, "Format incompatible.")
    identifier = uuid4()
    folder = STORAGE / str(identifier)
    folder.mkdir(parents=True)
    origin = folder / f"original{extension}"
    try:
        size = 0
        with origin.open("xb") as output:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(413, "Fichier trop volumineux.")
                output.write(chunk)
        if not size:
            raise HTTPException(415, "Fichier vide.")
        if source == "image":
            try:
                with open_image(
                    origin,
                    formats=[
                        {
                            ".jpg": "JPEG",
                            ".jpeg": "JPEG",
                            ".png": "PNG",
                            ".webp": "WEBP",
                        }[extension]
                    ],
                ) as img:
                    if img.width * img.height > 24_000_000:
                        raise HTTPException(413, "Image trop grande.")
                    img.verify()
            except (
                UnidentifiedImageError,
                OSError,
                SyntaxError,
                DecompressionBombError,
            ):
                raise HTTPException(415, "Contenu image invalide.") from None
        return start(
            identifier,
            source,
            name[:255],
            origin,
            threshold=threshold,
            imgsz=imgsz,
            frame_skip=frame_skip,
            annotation=annotation,
            blur_faces=blur_faces,
            allow_queue=allow_queue,
        )
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        file.file.close()


@api.post("/analysis/images", status_code=202)
def image(
    file: Annotated[UploadFile, File()],
    threshold: Annotated[float | None, Form(ge=0.15, le=1)] = None,
    imgsz: Annotated[int, Form(ge=320, le=960)] = 640,
    blur_faces: Annotated[bool | None, Form()] = None,
    annotation: Annotated[str | None, Form()] = None,
):
    if imgsz not in {320, 480, 640, 800, 960}:
        raise HTTPException(422, "Résolution d’inférence invalide.")
    return upload(
        "image",
        file,
        threshold=threshold,
        imgsz=imgsz,
        blur_faces=blur_faces,
        annotation=_parse_annotation_override(annotation),
    )


@api.post("/analysis/images/batch", status_code=202)
def image_batch(
    files: Annotated[list[UploadFile], File()],
    threshold: Annotated[float | None, Form(ge=0.15, le=1)] = None,
    imgsz: Annotated[int, Form(ge=320, le=960)] = 640,
    blur_faces: Annotated[bool | None, Form()] = None,
    annotation: Annotated[str | None, Form()] = None,
):
    if imgsz not in {320, 480, 640, 800, 960}:
        raise HTTPException(422, "Résolution d’inférence invalide.")
    if not files:
        raise HTTPException(422, "Sélectionnez au moins une image.")
    if len(files) > 20:
        raise HTTPException(422, "Maximum 20 images par lot.")
    require_model()
    parsed_ann = _parse_annotation_override(annotation)
    created = []
    for item in files:
        created.append(
            upload(
                "image",
                item,
                threshold=threshold,
                imgsz=imgsz,
                blur_faces=blur_faces,
                annotation=parsed_ann,
                allow_queue=True,
            )
        )
    return {"batch_id": str(uuid4()), "count": len(created), "sessions": created}


@api.post("/analysis/videos", status_code=202)
def video(
    file: Annotated[UploadFile, File()],
    threshold: Annotated[float | None, Form(ge=0.15, le=1)] = None,
    imgsz: Annotated[int, Form(ge=320, le=960)] = 640,
    frame_skip: Annotated[int, Form(ge=1, le=10)] = 1,
    blur_faces: Annotated[bool | None, Form()] = None,
    annotation: Annotated[str | None, Form()] = None,
):
    if imgsz not in {320, 480, 640, 800, 960}:
        raise HTTPException(422, "Résolution d’inférence invalide.")
    return upload(
        "video",
        file,
        threshold=threshold,
        imgsz=imgsz,
        frame_skip=frame_skip,
        blur_faces=blur_faces,
        annotation=_parse_annotation_override(annotation),
    )


@api.post("/live/sessions", status_code=202)
def live(data: Camera):
    require_model()
    identifier = uuid4()
    folder = STORAGE / str(identifier)
    folder.mkdir(parents=True)
    try:
        if data.rtsp_url:
            stream_url, masked = _validate_stream_url(data.rtsp_url)
            label = (data.name.strip() if data.name else "") or f"RTSP · {masked}"
            return start(
                identifier,
                "rtsp",
                label[:255],
                stream_url,
                record=data.record,
                threshold=data.threshold,
                imgsz=data.imgsz,
                frame_skip=data.frame_skip,
                blur_faces=data.blur_faces,
                forklift_alerts=data.forklift_alerts,
                annotation=data.annotation.model_dump(),
            )
        label = (data.name.strip() if data.name else "") or f"Camera {data.camera}"
        return start(
            identifier,
            "live",
            label[:255],
            data.camera,
            record=data.record,
            threshold=data.threshold,
            imgsz=data.imgsz,
            frame_skip=data.frame_skip,
            blur_faces=data.blur_faces,
            forklift_alerts=data.forklift_alerts,
            annotation=data.annotation.model_dump(),
        )
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def record_for(db, identifier):
    record = db.get(Analysis, identifier)
    if record is None:
        raise HTTPException(404, "Session introuvable.")
    return record


@api.get("/sessions")
def list_sessions(
    response: Response,
    offset: int = 0,
    limit: int = 25,
    source: Literal["image", "video", "live", "rtsp"] | None = None,
    status: str | None = None,
    query: Annotated[str | None, Query(max_length=80)] = None,
    order: Literal["newest", "oldest"] = "newest",
):
    direction = (
        Analysis.created_at.desc() if order == "newest" else Analysis.created_at.asc()
    )
    with transaction() as db:
        stmt = select(Analysis)
        count_stmt = select(func.count()).select_from(Analysis)
        filters = []
        if source:
            filters.append(Analysis.source == source)
        if status:
            filters.append(Analysis.status == status)
        if query:
            filters.append(Analysis.name.icontains(query, autoescape=True))
        for cond in filters:
            stmt = stmt.where(cond)
            count_stmt = count_stmt.where(cond)
        total = db.scalar(count_stmt) or 0
        rows = db.scalars(
            stmt.order_by(direction, Analysis.id)
            .offset(max(0, offset))
            .limit(min(max(limit, 1), 100))
        ).all()
        ids = [row.id for row in rows]
        inc_counts: dict[UUID, int] = {}
        if ids:
            inc_rows = db.execute(
                select(Incident.analysis_id, func.count())
                .where(
                    Incident.analysis_id.in_(ids),
                    Incident.status != "ARCHIVED",
                )
                .group_by(Incident.analysis_id)
            ).all()
            inc_counts = {analysis_id: int(cnt) for analysis_id, cnt in inc_rows}

    response.headers["X-Total-Count"] = str(total)
    payload = []
    for row in rows:
        encoded = jsonable_encoder(row)
        encoded["incident_count"] = inc_counts.get(row.id, 0)
        ext = "jpg" if row.source == "image" else "mp4"
        encoded["has_media"] = (STORAGE / str(row.id) / f"result.{ext}").is_file()
        payload.append(encoded)
    return payload


@api.delete("/sessions/{identifier}", status_code=204)
def delete_session(identifier: UUID):
    if identifier in jobs:
        raise HTTPException(409, "Impossible de supprimer une session active.")
    with transaction() as db:
        record = record_for(db, identifier)
        if record.status == "RUNNING":
            raise HTTPException(409, "Impossible de supprimer une session en cours.")
        db.delete(record)
    shutil.rmtree(STORAGE / str(identifier), ignore_errors=True)


@api.get("/sessions/{identifier}")
@api.get("/analysis/images/{identifier}")
@api.get("/analysis/videos/{identifier}")
def session_details(identifier: UUID):
    with transaction() as db:
        record = record_for(db, identifier)
        linked = db.scalars(
            select(Incident)
            .where(Incident.analysis_id == identifier)
            .order_by(Incident.created_at.asc())
        ).all()
        job = jobs.get(identifier)
        return {
            **jsonable_encoder(record),
            "progress": job.progress if job else None,
            "incidents": jsonable_encoder(linked),
        }


@api.post("/live/sessions/{identifier}/stop")
@api.post("/analysis/videos/{identifier}/cancel")
def stop(identifier: UUID):
    job = jobs.get(identifier)
    if job is None:
        raise HTTPException(409, "Session inactive.")
    job.stop.set()
    return {"status": "STOPPING"}


@api.get("/live/sessions/{identifier}/stream")
async def stream(identifier: UUID):
    job = jobs.get(identifier)
    if not job or job.source not in {"live", "rtsp"}:
        raise HTTPException(404, "Flux indisponible.")

    async def frames():
        previous = None
        while not job.finished.is_set():
            frame = job.jpeg
            if frame and frame is not previous:
                previous = frame
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            await asyncio.sleep(0.03)

    return StreamingResponse(
        frames(), media_type="multipart/x-mixed-replace; boundary=frame"
    )


@api.post("/live/sessions/{identifier}/snapshot")
def snapshot(identifier: UUID):
    job = jobs.get(identifier)
    frame = job.jpeg if job else None
    if not frame:
        raise HTTPException(404, "Aucune image disponible.")
    (STORAGE / str(identifier) / "snapshot.jpg").write_bytes(frame)
    return Response(frame, media_type="image/jpeg")


@api.get("/live/sessions/{identifier}/recording")
@api.get("/analysis/images/{identifier}/result")
@api.get("/analysis/videos/{identifier}/result")
def result(identifier: UUID):
    with transaction() as db:
        record = record_for(db, identifier)
        if record.status not in {"COMPLETED", "STOPPED"}:
            raise HTTPException(404, "Résultat indisponible.")
        ext = "jpg" if record.source == "image" else "mp4"
        path = STORAGE / str(identifier) / f"result.{ext}"
        if not path.is_file():
            raise HTTPException(404, "Média indisponible.")
        return FileResponse(path)


@api.get("/notifications")
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(default=40, ge=1, le=200),
):
    with transaction() as db:
        statement = select(Notification).order_by(Notification.created_at.desc())
        if unread_only:
            statement = statement.where(Notification.read.is_(False))
        items = db.scalars(statement.limit(limit)).all()
        unread_count = (
            db.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.read.is_(False))
            )
            or 0
        )
        return {"items": jsonable_encoder(items), "unread_count": unread_count}


@api.patch("/notifications/{identifier}/read")
def mark_notification_read(identifier: UUID):
    with transaction() as db:
        record = db.get(Notification, identifier, with_for_update=True)
        if record is None:
            raise HTTPException(404, "Notification introuvable.")
        record.read = True
        return jsonable_encoder(record)


@api.post("/notifications/read-all")
def mark_all_notifications_read():
    with transaction() as db:
        db.execute(
            update(Notification).where(Notification.read.is_(False)).values(read=True)
        )
    return {"status": "OK"}


@api.get("/incidents")
def incidents(
    response: Response,
    offset: int = 0,
    limit: int = 50,
    status: str | None = None,
    equipment: str | None = None,
    session_id: UUID | None = None,
    query: Annotated[str | None, Query(max_length=80)] = None,
    order: Literal["newest", "oldest"] = "newest",
):
    direction = (
        Incident.created_at.desc() if order == "newest" else Incident.created_at.asc()
    )
    with transaction() as db:
        statement = select(Incident)
        count_stmt = select(func.count()).select_from(Incident)
        filters = []
        if status:
            filters.append(Incident.status == status)
        else:
            filters.append(Incident.status != "ARCHIVED")
        if equipment:
            filters.append(Incident.equipment == equipment)
        if session_id:
            filters.append(Incident.analysis_id == session_id)
        if query:
            filters.append(
                or_(
                    Incident.equipment.icontains(query, autoescape=True),
                    Incident.comment.icontains(query, autoescape=True),
                )
            )
        for cond in filters:
            statement = statement.where(cond)
            count_stmt = count_stmt.where(cond)
        total = db.scalar(count_stmt) or 0
        rows = db.scalars(
            statement.order_by(direction, Incident.id)
            .offset(max(0, offset))
            .limit(min(max(limit, 1), 100))
        ).all()
        response.headers["X-Total-Count"] = str(total)
        return jsonable_encoder(rows)


@api.get("/incidents/{identifier}")
def get_incident(identifier: UUID):
    with transaction() as db:
        record = db.get(Incident, identifier)
        if record is None:
            raise HTTPException(404, "Incident introuvable.")
        session = db.get(Analysis, record.analysis_id)
        payload = jsonable_encoder(record)
        payload["session"] = (
            {
                "id": str(session.id),
                "name": session.name,
                "source": session.source,
                "model": session.model,
            }
            if session
            else None
        )
        return payload


@api.get("/incidents/{identifier}/snapshot")
def incident_snapshot(identifier: UUID):
    with transaction() as db:
        record = db.get(Incident, identifier)
        if record is None:
            raise HTTPException(404, "Incident introuvable.")
        session_id = record.analysis_id
    path = STORAGE / str(session_id) / "incidents" / f"{identifier}.jpg"
    if not path.is_file():
        raise HTTPException(404, "Capture d’incident indisponible.")
    return FileResponse(path, media_type="image/jpeg")


@api.patch("/incidents/{identifier}")
def change_incident(identifier: UUID, update_data: IncidentUpdate):
    with transaction() as db:
        record = db.get(Incident, identifier, with_for_update=True)
        if record is None:
            raise HTTPException(404, "Incident introuvable.")
        record.status, record.comment = update_data.status, update_data.comment
        record.resolved_at = now() if update_data.status == "RESOLVED" else None
        return jsonable_encoder(record)


@api.delete("/incidents/{identifier}", status_code=204)
def archive_incident(identifier: UUID):
    with transaction() as db:
        record = db.get(Incident, identifier, with_for_update=True)
        if record is None:
            raise HTTPException(404, "Incident introuvable.")
        if record.status not in {"RESOLVED", "FALSE_POSITIVE", "ARCHIVED"}:
            raise HTTPException(
                409, "Seuls les incidents clôturés peuvent être archivés."
            )
        record.status = "ARCHIVED"


@api.get("/analytics/incidents")
def incident_stats():
    with transaction() as db:
        rows = db.execute(
            select(Incident.equipment, func.count())
            .where(Incident.status != "ARCHIVED")
            .group_by(Incident.equipment)
        )
        equipment = {name: count for name, count in rows}
        by_status = dict(
            db.execute(select(Incident.status, func.count()).group_by(Incident.status))
            .all()
        )
        days = db.execute(
            select(func.date(Incident.created_at), func.count())
            .where(Incident.status != "ARCHIVED")
            .group_by(func.date(Incident.created_at))
            .order_by(func.date(Incident.created_at))
        )
        return {
            "equipment": equipment,
            "by_status": by_status,
            "daily": [{"day": str(day), "count": count} for day, count in days],
        }


@api.get("/analytics/compliance")
def compliance_stats():
    data = overview()
    return {
        "counts": data["observations"],
        "rate": data["compliance_rate"],
        "indeterminate_ratio": data["indeterminate_ratio"],
    }


@api.get("/analytics/sessions")
def session_metrics():
    with transaction() as db:
        rows = db.scalars(
            select(Analysis)
            .where(Analysis.status.in_(["COMPLETED", "STOPPED"]))
            .order_by(Analysis.created_at.desc())
            .limit(20)
        ).all()
    return [
        {
            "id": str(row.id),
            "name": row.name,
            "source": row.source,
            "status": row.status,
            "model": row.model,
            "created_at": row.created_at.isoformat(),
            "frames": row.result.get("frames", 0),
            "fps": row.result.get("fps"),
            "latency_ms": row.result.get("latency_ms"),
            "device": row.result.get("device"),
            "tracked_people": row.result.get("tracked_people", 0),
            "observations": row.result.get("observations", {}),
        }
        for row in rows
    ]


@api.get("/analytics/overview")
def overview():
    with transaction() as db:
        recent = db.scalars(
            select(Analysis).order_by(Analysis.created_at.desc()).limit(10)
        ).all()
        recent_incidents = db.scalars(
            select(Incident)
            .where(Incident.status != "ARCHIVED")
            .order_by(Incident.created_at.desc())
            .limit(8)
        ).all()
        complete = Analysis.status.in_(["COMPLETED", "STOPPED"])
        counts = dict.fromkeys(["COMPLIANT", "NON_COMPLIANT", "UNKNOWN", "PENDING"], 0)
        for res in db.scalars(select(Analysis.result).where(complete)):
            for state, count in res.get("observations", {}).items():
                if state in counts:
                    counts[state] += count
        known = counts["COMPLIANT"] + counts["NON_COMPLIANT"]
        total_obs = sum(counts.values())
        return {
            "sessions": db.scalar(
                select(func.count()).select_from(Analysis).where(complete)
            ),
            "incidents": db.scalar(
                select(func.count())
                .select_from(Incident)
                .where(Incident.status != "ARCHIVED")
            ),
            "open_incidents": db.scalar(
                select(func.count())
                .select_from(Incident)
                .where(Incident.status == "OPEN")
            ),
            "observations": counts,
            "compliance_rate": counts["COMPLIANT"] / known if known else None,
            "indeterminate_ratio": (
                (counts["UNKNOWN"] + counts["PENDING"]) / total_obs
                if total_obs
                else None
            ),
            "recent": jsonable_encoder(recent),
            "recent_incidents": jsonable_encoder(recent_incidents),
            "sources": dict(
                db.execute(
                    select(Analysis.source, func.count())
                    .where(complete)
                    .group_by(Analysis.source)
                )
                .all()
            ),
        }


def _brand_logo():
    from reportlab.graphics.shapes import Circle, Drawing, Polygon
    from reportlab.lib.colors import HexColor, white

    logo = Drawing(40, 40)
    logo.add(
        Polygon(
            [20, 38, 35, 31, 32, 12, 20, 3, 8, 12, 5, 31],
            fillColor=HexColor("#059669"),
            strokeColor=HexColor("#047857"),
        )
    )
    logo.add(Circle(20, 21, 5, fillColor=white, strokeColor=white))
    return logo


@api.get("/reports/incidents")
def export_incidents(format: Literal["csv", "pdf", "json"] = "csv"):
    with transaction() as db:
        entries = db.scalars(
            select(Incident)
            .where(Incident.status != "ARCHIVED")
            .order_by(Incident.created_at.desc())
        ).all()
    if format == "json":
        return jsonable_encoder(entries)
    if format == "pdf":
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

        buffer = io.BytesIO()
        styles = getSampleStyleSheet()
        content = [
            _brand_logo(),
            Paragraph("SafeWork AI — Rapport consolidé des incidents", styles["Title"]),
            Paragraph(
                escape(f"Généré le {now().strftime('%d/%m/%Y à %H:%M UTC')}"),
                styles["BodyText"],
            ),
            Paragraph(
                escape(f"Nombre total d’incidents actifs : {len(entries)}"),
                styles["BodyText"],
            ),
            Paragraph(
                "Ce document constitue une aide à la décision et ne remplace pas un contrôle réglementaire certifié.",
                styles["Italic"],
            ),
            Spacer(1, 12),
        ]
        if not entries:
            content.append(Paragraph("Aucun incident enregistré.", styles["BodyText"]))
        for entry in entries:
            ts = entry.evidence.get("timestamp")
            conf = entry.evidence.get("confidence")
            sev = entry.evidence.get("severity", "WARNING")
            ts_str = f"{ts:.2f} s" if isinstance(ts, (int, float)) else "—"
            conf_str = f"{conf:.0%}" if isinstance(conf, (int, float)) else "—"
            line = (
                f"[{entry.status}] {entry.equipment.upper()} ({sev}) · "
                f"{entry.created_at.strftime('%Y-%m-%d %H:%M UTC')} · t={ts_str} · conf={conf_str}"
            )
            if entry.comment:
                line += f" · Note : {entry.comment}"
            content.append(Paragraph(escape(line), styles["BodyText"]))
        SimpleDocTemplate(
            buffer, title="Rapport des incidents SafeWork AI", author="SafeWork AI"
        ).build(content)
        return Response(
            buffer.getvalue(),
            media_type="application/pdf",
            headers={"Content-Disposition": "attachment; filename=incidents.pdf"},
        )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "id",
            "session",
            "equipment",
            "severity",
            "status",
            "observed_at",
            "seconds",
            "confidence",
            "comment",
        ]
    )
    for entry in entries:
        writer.writerow(
            [
                entry.id,
                entry.analysis_id,
                entry.equipment,
                entry.evidence.get("severity", "WARNING"),
                entry.status,
                entry.created_at.isoformat(),
                entry.evidence.get("timestamp"),
                entry.evidence.get("confidence"),
                entry.comment,
            ]
        )
    return Response(
        buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=incidents.csv"},
    )


@api.get("/reports/sessions/{identifier}")
def report(identifier: UUID, format: Literal["json", "csv", "pdf"] = "pdf"):
    details = session_details(identifier)
    if format == "json":
        return details
    if format == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        if details["source"] == "image":
            writer.writerow(
                ["person", "compliance", "equipment", "state", "confidence"]
            )
            for index, person in enumerate(details["result"].get("people", []), 1):
                for name, value in person["equipment"].items():
                    writer.writerow(
                        [
                            index,
                            person["state"],
                            name,
                            value["state"],
                            value["confidence"],
                        ]
                    )
        else:
            writer.writerow(["equipment", "severity", "status", "seconds", "confidence"])
            for item in details["incidents"]:
                writer.writerow(
                    [
                        item["equipment"],
                        item["evidence"].get("severity", "WARNING"),
                        item["status"],
                        item["evidence"].get("timestamp"),
                        item["evidence"].get("confidence"),
                    ]
                )
        return Response(buffer.getvalue(), media_type="text/csv")

    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Image as ReportImage
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    buffer = io.BytesIO()
    styles = getSampleStyleSheet()
    labels = {
        "COMPLIANT": "Conformes",
        "NON_COMPLIANT": "Non conformes",
        "UNKNOWN": "Indéterminées",
        "PENDING": "En vérification",
    }
    observations = details["result"].get("observations", {})
    settings = details["config"]
    required = ", ".join(settings.get("required", [])) or "aucun"
    observations_text = (
        ", ".join(
            f"{labels.get(key, key)} {value}" for key, value in observations.items()
        )
        or "aucune"
    )
    lines = [
        f"Rapport {identifier}",
        f"Généré le {now().strftime('%d/%m/%Y à %H:%M UTC')}",
        f"Source {details['source']} | {details['name']}",
        f"Modèle {details['model']}",
        f"Règles appliquées : {required}. Seuil {settings.get('threshold', 0.5):.0%}. Confirmation {settings.get('confirmation_seconds', 3):g} s.",
        f"Statut {details['status']}",
        f"Observations : {observations_text}.",
        "Les résultats constituent une aide à la décision et ne constituent pas une certification réglementaire. Un EPI non observé reste indéterminé.",
        *(
            (
                f"{item['equipment']} ({item['evidence'].get('severity', 'WARNING')}) | {item['status']} | "
                + (
                    f"{item['evidence']['timestamp']:.2f} s"
                    if isinstance(item["evidence"].get("timestamp"), (int, float))
                    else "observation ponctuelle"
                )
            )
            for item in details["incidents"]
        ),
    ]
    content = [_brand_logo(), Paragraph("SafeWork AI", styles["Title"])]
    content.extend(Paragraph(escape(line), styles["BodyText"]) for line in lines)
    folder = STORAGE / str(identifier)
    still = folder / ("result.jpg" if details["source"] == "image" else "snapshot.jpg")
    if still.is_file():
        asset = ReportImage(str(still))
        scale = min(420 / asset.imageWidth, 260 / asset.imageHeight, 1)
        asset.drawWidth, asset.drawHeight = (
            asset.imageWidth * scale,
            asset.imageHeight * scale,
        )
        content.extend(
            [Spacer(1, 12), Paragraph("Capture annotée", styles["Heading3"]), asset]
        )
    SimpleDocTemplate(
        buffer, title="Rapport d’analyse SafeWork AI", author="SafeWork AI"
    ).build(content)
    return Response(buffer.getvalue(), media_type="application/pdf")


@api.websocket("/ws/{identifier}")
async def websocket(ws: WebSocket, identifier: UUID):
    if not local_origin(ws.headers.get("origin"), ws.headers.get("host", "")):
        await ws.close(code=1008)
        return
    await ws.accept()
    previous = None
    cursor = 0
    heartbeat = 0
    job = jobs.get(identifier)
    try:
        if job:
            await ws.send_json(
                {
                    "type": "SESSION_STARTED",
                    "session_id": str(identifier),
                    "timestamp": now().isoformat(),
                    "data": {"source": job.source},
                }
            )
        while job:
            for number, event in tuple(job.events):
                if number > cursor:
                    await ws.send_json(
                        {
                            "type": "INCIDENT_RESOLVED"
                            if event["resolved"]
                            else "INCIDENT_CREATED",
                            "session_id": str(identifier),
                            "timestamp": now().isoformat(),
                            "data": event,
                        }
                    )
                    cursor = number
            if job.finished.is_set():
                break
            update_data = job.progress
            if update_data and previous is not update_data:
                event_type = (
                    "ANALYSIS_PROGRESS"
                    if job.source == "video"
                    else "DETECTION_RESULT"
                )
                await ws.send_json(
                    {
                        "type": event_type,
                        "session_id": str(identifier),
                        "timestamp": now().isoformat(),
                        "data": update_data,
                    }
                )
                previous = update_data
            heartbeat += 1
            if heartbeat % 50 == 0:
                await ws.send_json(
                    {"type": "HEARTBEAT", "timestamp": now().isoformat()}
                )
            try:
                message = await asyncio.wait_for(ws.receive(), timeout=0.2)
                if message["type"] == "websocket.disconnect":
                    return
            except TimeoutError:
                pass
        if job and job.error:
            await ws.send_json(
                {
                    "type": "ERROR",
                    "session_id": str(identifier),
                    "timestamp": now().isoformat(),
                    "data": {"error": job.error},
                }
            )
        final_type = (
            "ANALYSIS_COMPLETED"
            if job and job.source in {"image", "video"}
            else "SESSION_STOPPED"
        )
        await ws.send_json(
            {
                "type": final_type,
                "session_id": str(identifier),
                "timestamp": now().isoformat(),
            }
        )
        await ws.close()
    except WebSocketDisconnect:
        return


@api.get("/active-learning/summary")
def active_learning_summary():
    with transaction() as db:
        rows = db.execute(
            select(Incident.status, func.count()).group_by(Incident.status)
        ).all()
        counts = {status: int(cnt) for status, cnt in rows}
    return {
        "counts": {
            "FALSE_POSITIVE": counts.get("FALSE_POSITIVE", 0),
            "RESOLVED": counts.get("RESOLVED", 0),
            "ACKNOWLEDGED": counts.get("ACKNOWLEDGED", 0),
            "OPEN": counts.get("OPEN", 0),
        },
        "exports": list_active_learning_exports(ACTIVE_LEARNING_ROOT),
    }


@api.post("/active-learning/export", status_code=201)
def active_learning_export(payload: ActiveLearningExportRequest):
    statuses = list(dict.fromkeys(payload.statuses))
    if not statuses:
        raise HTTPException(422, "Sélectionnez au moins un statut d’incident.")
    with transaction() as db:
        rows = db.scalars(
            select(Incident)
            .where(Incident.status.in_(statuses))
            .order_by(Incident.created_at.desc())
        ).all()
        analysis_ids = list({row.analysis_id for row in rows})
        analyses_by_id: dict[UUID, Analysis] = {}
        if analysis_ids:
            for item in db.scalars(
                select(Analysis).where(Analysis.id.in_(analysis_ids))
            ).all():
                analyses_by_id[item.id] = item

    export_items = []
    for row in rows:
        parent = analyses_by_id.get(row.analysis_id)
        detections = (
            (parent.result or {}).get("detections", []) if parent is not None else []
        )
        export_items.append(
            {
                "id": str(row.id),
                "analysis_id": str(row.analysis_id),
                "equipment": row.equipment,
                "status": row.status,
                "comment": row.comment,
                "detections": detections,
            }
        )

    if not export_items:
        raise HTTPException(
            404,
            "Aucun incident correspondant aux statuts demandés n’est disponible pour l’export.",
        )

    summary = export_active_learning_bundle(
        export_items,
        sessions_root=STORAGE,
        export_root=ACTIVE_LEARNING_ROOT,
    )
    if summary["samples"] == 0:
        raise HTTPException(
            404,
            "Aucune image source ou capture d’incident n’a été trouvée sur disque.",
        )
    return summary


@api.get("/active-learning/download/{export_id}")
def active_learning_download(export_id: str):
    if not EXPORT_ID_PATTERN.match(export_id):
        raise HTTPException(400, "Identifiant d’export invalide.")
    zip_path = (ACTIVE_LEARNING_ROOT / f"{export_id}.zip").resolve()
    if not zip_path.is_relative_to(ACTIVE_LEARNING_ROOT) or not zip_path.is_file():
        raise HTTPException(404, "Archive Active Learning introuvable.")
    return FileResponse(
        zip_path,
        media_type="application/zip",
        filename=f"{export_id}.zip",
    )


app.include_router(api)
