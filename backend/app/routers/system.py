"""System health, hardware capabilities, camera discovery, and notifications routes."""

from __future__ import annotations

import os
import platform
import re
import subprocess
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import OperationalError

from ai.training.runtime import select_device
from backend.app.config import MAX_BYTES, db_transaction
from backend.app.database import Notification
from backend.app.worker import detector_metadata, jobs, selection, training_runners

router = APIRouter(tags=["system"])


@router.get("/system/status")
@router.get("/health")
def health():
    try:
        with db_transaction() as db:
            db.execute(text("select 1"))
        db_ok = True
    except OperationalError:
        db_ok = False
    weights, stage = selection()
    meta = detector_metadata()
    return {
        "database": db_ok,
        "weights_available": weights.is_file(),
        "model": weights.name if weights.is_file() else None,
        "stage": stage if weights.is_file() else None,
        "device": meta.get("device")
        or select_device(os.getenv("SAFEWORK_DEVICE", "auto")),
        "active_jobs": len(jobs),
        "active_training": len(training_runners),
    }


@router.get("/system/info")
def system_info():
    return {
        "system": platform.system(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "retention_days": int(os.getenv("SAFEWORK_RETENTION_DAYS", "30")),
        "max_upload_mb": round(MAX_BYTES / (1024 * 1024)),
    }


@router.get("/system/devices")
def devices():
    import torch

    return {
        "mps": torch.backends.mps.is_available(),
        "cuda": torch.cuda.is_available(),
        "selected": select_device(os.getenv("SAFEWORK_DEVICE", "auto")),
    }


@router.get("/cameras")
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


@router.get("/notifications")
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(default=40, ge=1, le=200),
):
    with db_transaction() as db:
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


@router.patch("/notifications/{identifier}/read")
def mark_notification_read(identifier: UUID):
    with db_transaction() as db:
        record = db.get(Notification, identifier, with_for_update=True)
        if record is None:
            raise HTTPException(404, "Notification introuvable.")
        record.read = True
        return jsonable_encoder(record)


@router.post("/notifications/read-all")
def mark_all_notifications_read():
    with db_transaction() as db:
        db.execute(
            update(Notification).where(Notification.read.is_(False)).values(read=True)
        )
    return {"status": "OK"}
