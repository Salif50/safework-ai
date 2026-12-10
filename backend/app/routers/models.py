"""Model catalog, activation, benchmarking, local training jobs, and Active Learning routes."""

from __future__ import annotations

import json
import math
import os
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from typing import Annotated
from uuid import UUID
from zipfile import BadZipFile, ZipFile

import yaml
from fastapi import APIRouter, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse
from pydantic import Field
from sqlalchemy import func, select

from ai.datasets.active_learning import (
    export_active_learning_bundle,
    list_active_learning_exports,
)
from ai.inference.detector import Detector
from ai.training.publish import DIRECTORY, MANIFEST_NAME, WEIGHTS_NAME, checksum
from ai.training.runtime import select_device
from backend.app.config import (
    ALLOWED_ARTIFACTS,
    EXPORT_ID_PATTERN,
    MODEL_ID_PATTERN,
    active_learning_dir,
    db_transaction,
    storage_dir,
)
from backend.app.database import Analysis, Incident, Setting, TrainingJob, now
from backend.app.schemas import ActiveLearningExportRequest, TrainingRequest
from backend.app.worker import (
    EXPERIMENTS,
    LOCK,
    cancel_training_job,
    change_model,
    create_notification,
    detector_metadata,
    jobs,
    parse_results_csv,
    selection,
    start_training_job,
    training_runners,
)

router = APIRouter(tags=["models"])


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
    if weights.resolve() == (DIRECTORY / WEIGHTS_NAME).resolve() and manifest:
        experiment = manifest.get("experiment")
        test_metrics = _numeric_metrics(manifest)
        sha = manifest.get("sha256")
    elif weights.resolve().is_relative_to(EXPERIMENTS):
        experiment = weights.resolve().parents[1].name
        summary = _experiment_summary(weights.resolve().parents[1])
        metrics = summary["metrics"]
        test_metrics = summary["test_metrics"]
    return {
        "id": (
            "evaluated"
            if stage == "evaluated"
            and weights.resolve() == (DIRECTORY / WEIGHTS_NAME).resolve()
            else (experiment or "current")
        ),
        "name": weights.name,
        "bytes": weights.stat().st_size,
        "stage": stage,
        "experiment": experiment,
        "dataset": "Construction-PPE",
        "device": meta.get("device")
        or select_device(os.getenv("SAFEWORK_DEVICE", "auto")),
        "classes": meta.get("classes", []),
        "image_size": meta.get("image_size", 640),
        "metrics": metrics,
        "test_metrics": test_metrics,
        "sha256": sha,
        "updated_at": datetime.fromtimestamp(weights.stat().st_mtime, tz=UTC).isoformat(),
    }


@router.get("/models/active")
def active_model():
    return _active_model_payload()


@router.get("/models/experiments")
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


@router.get("/models/experiments/{name}/artifacts/{artifact:path}")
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


@router.get("/models/experiments/{name}/logs")
def experiment_logs(
    name: Annotated[str, Field(pattern=r"^[a-zA-Z0-9._-]{1,100}$")],
    tail: int = Query(default=120, ge=10, le=500),
):
    directory = (EXPERIMENTS / name).resolve()
    if directory.parent != EXPERIMENTS or not directory.is_dir():
        raise HTTPException(404, "Expérience introuvable.")
    log_path = None
    with db_transaction() as db:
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


@router.get("/models")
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


@router.get("/models/{model_id}")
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
        "active": active_weights.is_file()
        and active_weights.resolve() == weights.resolve(),
        "sha256": meta.get("sha256"),
        **summary,
    }


@router.post("/models/{model_id}/activate")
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
        with db_transaction() as db:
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


@router.post("/models/{model_id}/benchmark")
def benchmark_model(model_id: str, runs: int = Query(default=15, ge=5, le=50)):
    import cv2

    weights, _, meta = _resolve_trusted_model(model_id)
    dataset_root = Path("resources/datasets/construction-ppe")
    images = sorted(dataset_root.rglob("*.jpg")) if dataset_root.is_dir() else []
    if not images:
        raise HTTPException(
            404, "Aucune image locale de test disponible pour le benchmark."
        )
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


@router.post("/training/jobs", status_code=202)
def create_training_job(payload: TrainingRequest):
    try:
        job_id = start_training_job(payload.model_dump())
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from None
    return {"id": job_id, "status": "RUNNING"}


@router.get("/training/jobs")
def list_training_jobs():
    with db_transaction() as db:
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


@router.get("/training/jobs/{job_id}")
def get_training_job(job_id: UUID):
    with db_transaction() as db:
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


@router.post("/training/jobs/{job_id}/cancel")
def stop_training_job(job_id: UUID):
    if not cancel_training_job(job_id):
        raise HTTPException(409, "Entraînement inactif ou déjà terminé.")
    return {"status": "CANCELLING"}


@router.get("/training/jobs/{job_id}/metrics")
def training_job_metrics(job_id: UUID):
    with db_transaction() as db:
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


@router.get("/active-learning/summary")
def active_learning_summary():
    with db_transaction() as db:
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
        "exports": list_active_learning_exports(active_learning_dir()),
    }


@router.post("/active-learning/export", status_code=201)
def active_learning_export(payload: ActiveLearningExportRequest):
    statuses = list(dict.fromkeys(payload.statuses))
    if not statuses:
        raise HTTPException(422, "Sélectionnez au moins un statut d’incident.")
    with db_transaction() as db:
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
        sessions_root=storage_dir(),
        export_root=active_learning_dir(),
    )
    if summary["samples"] == 0:
        raise HTTPException(
            404,
            "Aucune image source ou capture d’incident n’a été trouvée sur disque.",
        )
    return summary


@router.get("/active-learning/download/{export_id}")
def active_learning_download(export_id: str):
    if not EXPORT_ID_PATTERN.match(export_id):
        raise HTTPException(400, "Identifiant d’export invalide.")
    root = active_learning_dir()
    zip_path = (root / f"{export_id}.zip").resolve()
    if not zip_path.is_relative_to(root) or not zip_path.is_file():
        raise HTTPException(404, "Archive Active Learning introuvable.")
    return FileResponse(
        zip_path,
        media_type="application/zip",
        filename=f"{export_id}.zip",
    )
