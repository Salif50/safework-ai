"""Image, batch image, video, live webcam/RTSP analysis, session history, and WebSocket routes."""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, StreamingResponse
from PIL import UnidentifiedImageError
from PIL.Image import DecompressionBombError
from PIL.Image import open as open_image
from sqlalchemy import func, select

from backend.app.config import (
    MAX_BYTES,
    TYPES,
    db_transaction,
    local_origin,
    storage_dir,
)
from backend.app.database import Analysis, Incident, now
from backend.app.routers.rules import get_rules
from backend.app.schemas import AnnotationOptions, Camera, validate_stream_url
from backend.app.worker import (
    LOCK,
    POOL,
    Job,
    jobs,
    process,
    selection,
    training_runners,
)

router = APIRouter(tags=["analysis"])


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


def start_session(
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
    language: Literal["fr", "en"] = "fr",
    augment: bool = False,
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
            "language": language,
            "augment": augment,
        }
        if threshold is not None:
            rules["threshold"] = threshold
        if blur_faces is not None:
            rules["blur_faces"] = blur_faces
        if forklift_alerts is not None:
            rules["forklift_alerts"] = forklift_alerts
        with db_transaction() as db:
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


def upload_media(
    source: str,
    file: UploadFile,
    *,
    threshold: float | None = None,
    imgsz: int = 640,
    frame_skip: int = 1,
    annotation: dict | None = None,
    blur_faces: bool | None = None,
    language: Literal["fr", "en"] = "fr",
    augment: bool = False,
    allow_queue: bool = False,
):
    require_model()
    name = Path(file.filename or "media").name
    extension = Path(name).suffix.lower()
    if extension not in TYPES[source]:
        raise HTTPException(415, "Format incompatible.")
    identifier = uuid4()
    folder = storage_dir() / str(identifier)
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
        return start_session(
            identifier,
            source,
            name[:255],
            origin,
            threshold=threshold,
            imgsz=imgsz,
            frame_skip=frame_skip,
            annotation=annotation,
            blur_faces=blur_faces,
            language=language,
            augment=augment,
            allow_queue=allow_queue,
        )
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        file.file.close()


def record_for(db, identifier):
    record = db.get(Analysis, identifier)
    if record is None:
        raise HTTPException(404, "Session introuvable.")
    return record


@router.post("/analysis/images", status_code=202)
def image(
    file: Annotated[UploadFile, File()],
    threshold: Annotated[float | None, Form(ge=0.15, le=1)] = None,
    imgsz: Annotated[int, Form(ge=320, le=960)] = 800,
    blur_faces: Annotated[bool | None, Form()] = None,
    augment: Annotated[bool, Form()] = True,
    language: Annotated[Literal["fr", "en"], Form()] = "fr",
    annotation: Annotated[str | None, Form()] = None,
):
    if imgsz not in {320, 480, 640, 800, 960}:
        raise HTTPException(422, "Résolution d’inférence invalide.")
    return upload_media(
        "image",
        file,
        threshold=threshold,
        imgsz=imgsz,
        blur_faces=blur_faces,
        language=language,
        augment=augment,
        annotation=_parse_annotation_override(annotation),
    )


@router.post("/analysis/images/batch", status_code=202)
def image_batch(
    files: Annotated[list[UploadFile], File()],
    threshold: Annotated[float | None, Form(ge=0.15, le=1)] = None,
    imgsz: Annotated[int, Form(ge=320, le=960)] = 800,
    blur_faces: Annotated[bool | None, Form()] = None,
    augment: Annotated[bool, Form()] = True,
    language: Annotated[Literal["fr", "en"], Form()] = "fr",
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
    created = [
        upload_media(
            "image",
            item,
            threshold=threshold,
            imgsz=imgsz,
            blur_faces=blur_faces,
            language=language,
            augment=augment,
            annotation=parsed_ann,
            allow_queue=True,
        )
        for item in files
    ]
    return {"batch_id": str(uuid4()), "count": len(created), "sessions": created}


@router.post("/analysis/videos", status_code=202)
def video(
    file: Annotated[UploadFile, File()],
    threshold: Annotated[float | None, Form(ge=0.15, le=1)] = None,
    imgsz: Annotated[int, Form(ge=320, le=960)] = 640,
    frame_skip: Annotated[int, Form(ge=1, le=10)] = 1,
    blur_faces: Annotated[bool | None, Form()] = None,
    language: Annotated[Literal["fr", "en"], Form()] = "fr",
    annotation: Annotated[str | None, Form()] = None,
):
    if imgsz not in {320, 480, 640, 800, 960}:
        raise HTTPException(422, "Résolution d’inférence invalide.")
    return upload_media(
        "video",
        file,
        threshold=threshold,
        imgsz=imgsz,
        frame_skip=frame_skip,
        blur_faces=blur_faces,
        language=language,
        annotation=_parse_annotation_override(annotation),
    )


@router.post("/live/sessions", status_code=202)
def live(data: Camera):
    require_model()
    identifier = uuid4()
    folder = storage_dir() / str(identifier)
    folder.mkdir(parents=True)
    try:
        if data.rtsp_url:
            stream_url, masked = validate_stream_url(data.rtsp_url)
            label = (data.name.strip() if data.name else "") or f"RTSP · {masked}"
            return start_session(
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
                language=data.language,
                annotation=data.annotation.model_dump(),
            )
        label = (data.name.strip() if data.name else "") or f"Camera {data.camera}"
        return start_session(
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
            language=data.language,
            annotation=data.annotation.model_dump(),
        )
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


@router.get("/sessions")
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
    with db_transaction() as db:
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
    root = storage_dir()
    payload = []
    for row in rows:
        encoded = jsonable_encoder(row)
        encoded["incident_count"] = inc_counts.get(row.id, 0)
        ext = "jpg" if row.source == "image" else "mp4"
        encoded["has_media"] = (root / str(row.id) / f"result.{ext}").is_file()
        payload.append(encoded)
    return payload


@router.delete("/sessions/{identifier}", status_code=204)
def delete_session(identifier: UUID):
    if identifier in jobs:
        raise HTTPException(409, "Impossible de supprimer une session active.")
    with db_transaction() as db:
        record = record_for(db, identifier)
        if record.status == "RUNNING":
            raise HTTPException(409, "Impossible de supprimer une session en cours.")
        db.delete(record)
    shutil.rmtree(storage_dir() / str(identifier), ignore_errors=True)


@router.get("/sessions/{identifier}")
@router.get("/analysis/images/{identifier}")
@router.get("/analysis/videos/{identifier}")
def session_details(identifier: UUID):
    with db_transaction() as db:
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


@router.post("/live/sessions/{identifier}/stop")
@router.post("/analysis/videos/{identifier}/cancel")
def stop(identifier: UUID):
    job = jobs.get(identifier)
    if job is None:
        raise HTTPException(409, "Session inactive.")
    job.stop.set()
    return {"status": "STOPPING"}


@router.get("/live/sessions/{identifier}/stream")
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


@router.post("/live/sessions/{identifier}/snapshot")
def snapshot(identifier: UUID):
    job = jobs.get(identifier)
    frame = job.jpeg if job else None
    if not frame:
        raise HTTPException(404, "Aucune image disponible.")
    (storage_dir() / str(identifier) / "snapshot.jpg").write_bytes(frame)
    return Response(frame, media_type="image/jpeg")


@router.get("/live/sessions/{identifier}/recording")
@router.get("/analysis/images/{identifier}/result")
@router.get("/analysis/videos/{identifier}/result")
def result(identifier: UUID):
    with db_transaction() as db:
        record = record_for(db, identifier)
        if record.status not in {"COMPLETED", "STOPPED"}:
            raise HTTPException(404, "Résultat indisponible.")
        ext = "jpg" if record.source == "image" else "mp4"
        path = storage_dir() / str(identifier) / f"result.{ext}"
        if not path.is_file():
            raise HTTPException(404, "Média indisponible.")
        return FileResponse(path)


@router.websocket("/ws/{identifier}")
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
                            "type": (
                                "INCIDENT_RESOLVED"
                                if event.get("resolved")
                                else "INCIDENT_CREATED"
                            ),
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
