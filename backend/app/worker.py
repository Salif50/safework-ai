import csv
import json
import logging
import math
import os
import queue
import signal
import subprocess
import sys
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic
from uuid import UUID, uuid4

import yaml
from fastapi.encoders import jsonable_encoder

from ai.inference.detector import Detector, annotate
from ai.rules.compliance import EquipmentState, threshold_for
from ai.training.publish import DIRECTORY, MANIFEST_NAME, WEIGHTS_NAME, checksum
from backend.app.database import (
    Analysis,
    Incident,
    Notification,
    Setting,
    TrainingJob,
    now,
    transaction,
)

STORAGE = Path(os.getenv("SAFEWORK_STORAGE", "storage/sessions")).resolve()
LOGS = Path(os.getenv("SAFEWORK_LOGS", "storage/logs")).resolve()
EXPERIMENTS = Path("experiments").resolve()
DEFAULT_WEIGHTS = Path("storage/models/best.pt").resolve()
WEIGHTS = Path(os.getenv("SAFEWORK_WEIGHTS", str(DEFAULT_WEIGHTS))).resolve()


def _initial_stage() -> str:
    env_stage = os.getenv("SAFEWORK_MODEL_STAGE")
    if env_stage:
        return env_stage
    manifest = DIRECTORY / MANIFEST_NAME
    if (
        WEIGHTS == (DIRECTORY / WEIGHTS_NAME).resolve()
        and WEIGHTS.is_file()
        and manifest.is_file()
    ):
        try:
            meta = json.loads(manifest.read_text())
            if checksum(WEIGHTS) == meta.get("sha256"):
                return "evaluated"
        except (OSError, ValueError):
            pass
    return "configured"


selected = (WEIGHTS, _initial_stage())
POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="vision")
LOCK = Lock()
detector: Detector | None = None
logger = logging.getLogger(__name__)

DEFAULT_SEVERITY = {
    "helmet": "CRITICAL",
    "vest": "WARNING",
    "goggles": "WARNING",
    "gloves": "WARNING",
    "boots": "WARNING",
    "forklift_proximity": "CRITICAL",
    "zone_intrusion": "CRITICAL",
}


@dataclass
class Job:
    id: UUID
    source: str
    stop: Event = field(default_factory=Event)
    finished: Event = field(default_factory=Event)
    jpeg: bytes | None = None
    progress: dict = field(default_factory=dict)
    events: deque = field(default_factory=lambda: deque(maxlen=128))
    event_number: int = 0
    error: str | None = None


@dataclass
class TrainingRunner:
    id: UUID
    process: subprocess.Popen
    log_path: Path
    config_path: Path
    before_dirs: set[str]
    cancelled: Event = field(default_factory=Event)
    experiment_name: str | None = None


jobs: dict[UUID, Job] = {}
training_runners: dict[UUID, TrainingRunner] = {}


def load_detector(weights: Path) -> Detector:
    return Detector(weights, device=os.getenv("SAFEWORK_DEVICE", "auto"))


def initialize_model() -> Detector:
    global detector
    if detector is None:
        detector = load_detector(selection()[0])
    return detector


def change_model(weights: Path, stage: str) -> Detector:
    global detector, selected
    model = load_detector(weights)
    detector = model
    selected = (weights.resolve(), stage)
    return model


def selection() -> tuple[Path, str]:
    return selected


def detector_metadata() -> dict:
    if detector is None:
        return {}
    return {
        "device": detector.device,
        "classes": detector.classes,
        "image_size": detector.image_size,
    }


def restore_saved_model() -> None:
    """Restore persisted local active model selection unless overridden by env."""
    if os.getenv("SAFEWORK_WEIGHTS"):
        return
    try:
        with transaction() as db:
            record = db.get(Setting, "active_model")
            if not record or not isinstance(record.value, dict):
                return
            path_str = record.value.get("path")
            stage = record.value.get("stage", "configured")
            if not isinstance(path_str, str):
                return
            candidate = Path(path_str).resolve()
            allowed_roots = (DIRECTORY.resolve(), EXPERIMENTS)
            if not any(
                candidate.is_relative_to(root) for root in allowed_roots
            ) or not candidate.is_file():
                return
            if stage == "evaluated":
                manifest = DIRECTORY / MANIFEST_NAME
                if not manifest.is_file():
                    return
                meta = json.loads(manifest.read_text())
                if checksum(candidate) != meta.get("sha256"):
                    return
            change_model(candidate, stage)
    except Exception:
        logger.warning("Could not restore persisted active model", exc_info=True)


def create_notification(
    *,
    kind: str,
    title: str,
    message: str,
    severity: str = "INFO",
    incident_id: UUID | None = None,
    analysis_id: UUID | None = None,
) -> None:
    try:
        with transaction() as db:
            db.add(
                Notification(
                    id=uuid4(),
                    incident_id=incident_id,
                    analysis_id=analysis_id,
                    kind=kind,
                    severity=severity,
                    title=title[:160],
                    message=message[:1000],
                    read=False,
                )
            )
    except Exception:
        logger.exception("Failed to persist notification")


def persist_events(
    identifier: UUID,
    events,
    *,
    source: str,
    model_name: str,
    rules: dict,
    annotated_frame=None,
    cooldown_tracker: dict[str, float] | None = None,
):
    if not events:
        return
    severity_map = {**DEFAULT_SEVERITY, **(rules.get("severity") or {})}
    cooldown = float(rules.get("cooldown_seconds", 0.0) or 0.0)
    folder = STORAGE / str(identifier) / "incidents"
    with transaction() as db:
        for event in events:
            if event.resolved:
                record = db.get(Incident, event.id, with_for_update=True)
                if record and record.status in {"OPEN", "ACKNOWLEDGED"}:
                    record.status = "RESOLVED"
                    record.resolved_at = now()
                    record.evidence = {
                        **record.evidence,
                        "duration": max(0.0, event.timestamp - event.started_at),
                    }
                    db.add(
                        Notification(
                            id=uuid4(),
                            incident_id=record.id,
                            analysis_id=identifier,
                            kind="INCIDENT_RESOLVED",
                            severity="INFO",
                            title=f"Incident résolu · {event.equipment}",
                            message=(
                                f"Conformité rétablie pour {event.equipment} "
                                f"(suivi #{event.track_id}, t={event.timestamp:.1f}s)."
                            ),
                            read=False,
                        )
                    )
            else:
                has_snapshot = False
                if annotated_frame is not None:
                    try:
                        import cv2

                        folder.mkdir(parents=True, exist_ok=True)
                        snap_path = folder / f"{event.id}.jpg"
                        has_snapshot = bool(
                            cv2.imwrite(
                                str(snap_path),
                                annotated_frame,
                                [cv2.IMWRITE_JPEG_QUALITY, 88],
                            )
                        )
                    except OSError:
                        logger.warning(
                            "Failed to write incident snapshot for %s", event.id
                        )
                severity = severity_map.get(event.equipment, "WARNING")
                evidence = {
                    **jsonable_encoder(event),
                    "severity": severity,
                    "source": source,
                    "model": model_name,
                    "snapshot": has_snapshot,
                    "rules_required": rules.get("required", []),
                    "threshold": rules.get("threshold", 0.5),
                }
                db.add(
                    Incident(
                        id=event.id,
                        analysis_id=identifier,
                        equipment=event.equipment,
                        evidence=evidence,
                    )
                )
                last_alert = (
                    cooldown_tracker.get(event.equipment, -1e9)
                    if cooldown_tracker is not None
                    else -1e9
                )
                if event.timestamp - last_alert >= cooldown:
                    if cooldown_tracker is not None:
                        cooldown_tracker[event.equipment] = event.timestamp
                    db.add(
                        Notification(
                            id=uuid4(),
                            incident_id=event.id,
                            analysis_id=identifier,
                            kind="INCIDENT_CREATED",
                            severity=severity,
                            title=f"Violation confirmée · {event.equipment}",
                            message=(
                                f"Absence confirmée ({event.equipment}) sur {source} "
                                f"· suivi #{event.track_id} · confiance {event.confidence:.0%}."
                            ),
                            read=False,
                        )
                    )


def persist_image_incidents(
    identifier: UUID,
    people,
    *,
    model_name: str,
    rules: dict,
    annotated_frame=None,
) -> list[dict]:
    """Persist point-in-time incidents for explicitly ABSENT PPE on static images."""
    absent_items: list[tuple[int, str, float]] = []
    for person_index, assessment in enumerate(people, start=1):
        for equipment, evidence in assessment.equipment.items():
            if evidence.state == EquipmentState.ABSENT:
                absent_items.append(
                    (person_index, equipment, float(evidence.confidence or 0.0))
                )
    if not absent_items:
        return []

    severity_map = {**DEFAULT_SEVERITY, **(rules.get("severity") or {})}
    folder = STORAGE / str(identifier) / "incidents"
    recorded: list[dict] = []
    with transaction() as db:
        for person_index, equipment, confidence in absent_items:
            incident_id = uuid4()
            has_snapshot = False
            if annotated_frame is not None:
                try:
                    import cv2

                    folder.mkdir(parents=True, exist_ok=True)
                    snap_path = folder / f"{incident_id}.jpg"
                    has_snapshot = bool(
                        cv2.imwrite(
                            str(snap_path),
                            annotated_frame,
                            [cv2.IMWRITE_JPEG_QUALITY, 88],
                        )
                    )
                except OSError:
                    logger.warning(
                        "Failed to write image incident snapshot for %s", incident_id
                    )
            severity = severity_map.get(equipment, "WARNING")
            evidence_payload = {
                "id": str(incident_id),
                "track_id": None,
                "person_index": person_index,
                "equipment": equipment,
                "started_at": None,
                "timestamp": None,
                "confidence": confidence,
                "resolved": False,
                "observation_type": "point_in_time",
                "temporal_tracking": False,
                "severity": severity,
                "source": "image",
                "model": model_name,
                "snapshot": has_snapshot,
                "rules_required": rules.get("required", []),
                "threshold": rules.get("threshold", 0.5),
            }
            db.add(
                Incident(
                    id=incident_id,
                    analysis_id=identifier,
                    equipment=equipment,
                    evidence=evidence_payload,
                )
            )
            db.add(
                Notification(
                    id=uuid4(),
                    incident_id=incident_id,
                    analysis_id=identifier,
                    kind="INCIDENT_CREATED",
                    severity=severity,
                    title=f"Non-conformité image · {equipment}",
                    message=(
                        f"Absence détectée ({equipment}) sur image statique "
                        f"· personne #{person_index} · confiance {confidence:.0%} "
                        "(observation ponctuelle)."
                    ),
                    read=False,
                )
            )
            recorded.append(evidence_payload)
    return recorded


def persist_hazard_alerts(
    identifier: UUID,
    hazards,
    *,
    source: str,
    model_name: str,
    rules: dict,
    timestamp: float | None = None,
    annotated_frame=None,
    hazard_cooldown: dict[tuple, float] | None = None,
) -> list[dict]:
    """Persist spatial hazard incidents (forklift proximity & restricted zone intrusion)."""
    if not hazards:
        return []
    severity_map = {**DEFAULT_SEVERITY, **(rules.get("severity") or {})}
    cooldown = max(5.0, float(rules.get("cooldown_seconds", 10.0) or 10.0))
    folder = STORAGE / str(identifier) / "incidents"
    recorded: list[dict] = []
    now_ts = float(timestamp) if timestamp is not None else 0.0

    with transaction() as db:
        for hazard in hazards:
            key = (
                hazard.kind,
                hazard.zone or "",
                hazard.track_id if hazard.track_id is not None else hazard.person_index,
            )
            if hazard_cooldown is not None:
                last_at = hazard_cooldown.get(key, -1e9)
                if now_ts - last_at < cooldown:
                    continue
                hazard_cooldown[key] = now_ts

            incident_id = uuid4()
            has_snapshot = False
            if annotated_frame is not None:
                try:
                    import cv2

                    folder.mkdir(parents=True, exist_ok=True)
                    snap_path = folder / f"{incident_id}.jpg"
                    has_snapshot = bool(
                        cv2.imwrite(
                            str(snap_path),
                            annotated_frame,
                            [cv2.IMWRITE_JPEG_QUALITY, 88],
                        )
                    )
                except OSError:
                    logger.warning(
                        "Failed to write hazard snapshot for %s", incident_id
                    )

            severity = severity_map.get(hazard.kind, "CRITICAL")
            payload = {
                "id": str(incident_id),
                "track_id": hazard.track_id,
                "person_index": hazard.person_index,
                "equipment": hazard.kind,
                "zone": hazard.zone,
                "distance_ratio": hazard.distance_ratio,
                "started_at": timestamp,
                "timestamp": timestamp,
                "confidence": float(hazard.confidence),
                "resolved": False,
                "observation_type": (
                    "point_in_time" if source == "image" else "spatial_hazard"
                ),
                "temporal_tracking": source != "image",
                "severity": severity,
                "source": source,
                "model": model_name,
                "snapshot": has_snapshot,
                "detail": hazard.detail,
            }
            db.add(
                Incident(
                    id=incident_id,
                    analysis_id=identifier,
                    equipment=hazard.kind,
                    evidence=payload,
                )
            )
            title = (
                "Alerte proximité chariot"
                if hazard.kind == "forklift_proximity"
                else f"Intrusion zone · {hazard.zone or 'Danger'}"
            )
            db.add(
                Notification(
                    id=uuid4(),
                    incident_id=incident_id,
                    analysis_id=identifier,
                    kind="INCIDENT_CREATED",
                    severity=severity,
                    title=title,
                    message=hazard.detail or f"{title} sur {source}.",
                    read=False,
                )
            )
            recorded.append(payload)
    return recorded


class BoundedCameraReader:
    """Dedicated camera/RTSP capture thread backed by a bounded queue with warmup & auto-reconnect."""

    def __init__(self, source: int | str, maxsize: int = 2):
        import cv2

        self.source = source
        self.is_network = isinstance(source, str)
        self.capture = self._open(cv2)
        if not self.capture.isOpened():
            self.capture.release()
            msg = (
                "Flux RTSP/IP inaccessible ou identifiants invalides."
                if self.is_network
                else "Caméra indisponible ou autorisation macOS refusée."
            )
            raise ValueError(msg)
        # Read FPS before starting capture thread to avoid concurrent VideoCapture access.
        raw_fps = float(self.capture.get(cv2.CAP_PROP_FPS) or 0.0)
        self.fps = raw_fps if 0 < raw_fps <= 240 else 30.0
        self.queue: queue.Queue = queue.Queue(maxsize=maxsize)
        self.stop_event = Event()
        self.error: str | None = None
        self.thread = Thread(
            target=self._run,
            name=f"camera-{'rtsp' if self.is_network else source}",
            daemon=True,
        )
        self.thread.start()

    def _open(self, cv2, *, force_default_backend: bool = False):
        if self.is_network:
            cap = cv2.VideoCapture(self.source, cv2.CAP_FFMPEG)
        elif not force_default_backend and sys.platform == "darwin":
            cap = cv2.VideoCapture(self.source, cv2.CAP_AVFOUNDATION)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(self.source)
        else:
            cap = cv2.VideoCapture(self.source)
        try:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except cv2.error:
            logger.debug("Camera backend does not support CAP_PROP_BUFFERSIZE")
        return cap

    def _run(self) -> None:
        from time import sleep

        import cv2

        retries = 0
        warmup_failures = 0
        transient_failures = 0
        got_frame = False
        reopened_local = False

        while not self.stop_event.is_set():
            ok, frame = self.capture.read()
            if not ok or frame is None or getattr(frame, "size", 0) == 0:
                if self.is_network:
                    if retries < 5 and not self.stop_event.is_set():
                        retries += 1
                        logger.warning(
                            "RTSP stream drop; reconnect attempt %d/5", retries
                        )
                        self.capture.release()
                        sleep(min(4.0, 0.5 * retries))
                        self.capture = self._open(cv2)
                        continue
                    self.error = "Flux RTSP/IP interrompu après 5 tentatives de reconnexion."
                    self.stop_event.set()
                    break

                # Local webcam (macOS AVFoundation / Continuity Camera) frequently returns
                # empty reads during sensor warmup (0.2s–3s) or transient drops.
                if not got_frame:
                    warmup_failures += 1
                    if warmup_failures == 45 and not reopened_local:
                        reopened_local = True
                        logger.warning(
                            "Camera %s returned no frames during warmup; reopening capture",
                            self.source,
                        )
                        self.capture.release()
                        sleep(0.25)
                        self.capture = self._open(cv2, force_default_backend=True)
                        continue
                    if warmup_failures < 90:
                        sleep(0.05)
                        continue
                    self.error = (
                        "La caméra s’est ouverte mais n’envoie aucune image "
                        "(vérifiez qu’aucune autre application ne l’utilise ou essayez un autre périphérique)."
                    )
                    self.stop_event.set()
                    break

                transient_failures += 1
                if transient_failures < 20:
                    sleep(0.05)
                    continue
                self.error = "Flux caméra interrompu de manière inattendue."
                self.stop_event.set()
                break

            got_frame = True
            retries = 0
            warmup_failures = 0
            transient_failures = 0
            if self.queue.full():
                try:
                    self.queue.get_nowait()
                except queue.Empty:
                    pass
            try:
                self.queue.put_nowait(frame)
            except queue.Full:
                pass

    def read(self, timeout: float = 2.0):
        try:
            return True, self.queue.get(timeout=timeout)
        except queue.Empty:
            return False, None

    def release(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=2.0)
        self.capture.release()


def video_writer(path, width, height, fps):
    return subprocess.Popen(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{width}x{height}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-an",
            "-vf",
            "pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(path),
        ],
        stdin=subprocess.PIPE,
    )


def process(job: Job, input_source, rules: dict):
    capture = None
    camera_reader = None
    writer = None
    folder = STORAGE / str(job.id)
    status, result = "FAILED", {}
    counts = Counter()
    tracks = set()
    cooldown_tracker: dict[str, float] = {}
    hazard_cooldown: dict[tuple, float] = {}
    started = monotonic()
    model_name = selection()[0].name
    frame_skip = max(1, min(10, int(rules.get("frame_skip", 1) or 1)))
    imgsz = int(rules.get("imgsz", 640) or 640)
    class_thresholds = rules.get("class_thresholds") or None
    zones = rules.get("zones") or None
    forklift_alerts = bool(rules.get("forklift_alerts", True))
    forklift_proximity_ratio = float(rules.get("forklift_proximity_ratio", 0.35) or 0.35)
    language = "en" if str(rules.get("language", "fr")).lower().startswith("en") else "fr"
    augment = bool(rules.get("augment", False)) and job.source == "image"
    blur_faces = bool(
        rules.get("blur_faces", False)
        or (rules.get("annotation") or {}).get("blur_faces", False)
    )
    try:
        import cv2

        active_detector = initialize_model()
        if job.source == "image":
            frame = cv2.imread(str(input_source))
            if frame is None:
                raise ValueError("Image illisible.")
            tracker, fps, total = None, 0.0, 1
        elif job.source in {"live", "rtsp"}:
            cam_src = input_source if isinstance(input_source, str) else int(input_source)
            camera_reader = BoundedCameraReader(cam_src, maxsize=2)
            tracker = active_detector.tracked(rules["confirmation_seconds"])
            fps = camera_reader.fps
            total = None
        else:
            capture = cv2.VideoCapture(str(input_source))
            if not capture.isOpened():
                raise ValueError("Vidéo illisible ou codec non supporté.")
            tracker = active_detector.tracked(rules["confirmation_seconds"])
            fps = capture.get(cv2.CAP_PROP_FPS)
            total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) or None
            if not 0 < fps <= 240:
                raise ValueError("Cadence vidéo indéterminée.")

        index, raw_index, timestamp = 0, 0, 0.0
        last_prediction = None
        while not job.stop.is_set():
            if camera_reader is not None:
                success, frame = camera_reader.read(timeout=2.0)
                if not success:
                    if camera_reader.stop_event.is_set():
                        break
                    continue
            elif capture is not None:
                success, frame = capture.read()
                if not success:
                    break
            height, width = frame.shape[:2]
            if width * height > 24_000_000:
                raise ValueError("Résolution maximale dépassée.")
            raw_index += 1
            if job.source == "video":
                observed = capture.get(cv2.CAP_PROP_POS_MSEC) / 1000
                timestamp = (
                    observed
                    if observed > timestamp
                    else max(timestamp, (raw_index - 1) / fps)
                )
            elif job.source in {"live", "rtsp"}:
                timestamp = monotonic() - started

            should_infer = (
                job.source == "image"
                or frame_skip == 1
                or last_prediction is None
                or (raw_index - 1) % frame_skip == 0
            )
            if should_infer:
                prediction = active_detector.predict(
                    frame,
                    required=tuple(rules["required"]),
                    threshold=rules["threshold"],
                    tracker=tracker,
                    timestamp=timestamp,
                    image_size=imgsz,
                    class_thresholds=class_thresholds,
                    zones=zones,
                    forklift_alerts=forklift_alerts,
                    forklift_proximity_ratio=forklift_proximity_ratio,
                    augment=augment,
                )
                last_prediction = prediction
            else:
                prediction = last_prediction

            index += 1
            elapsed = max(1e-6, monotonic() - started)
            if should_infer:
                for person in prediction.people:
                    counts[person.state.value] += 1
                    if person.person.track_id is not None:
                        tracks.add(person.person.track_id)

            output = annotate(
                frame,
                prediction,
                rules["threshold"],
                rules.get("annotation"),
                zones=zones,
                blur_faces=blur_faces,
                language=language,
                class_thresholds=class_thresholds,
            )
            frame_events = []
            if should_infer and job.source == "image":
                frame_events = persist_image_incidents(
                    job.id,
                    prediction.people,
                    model_name=model_name,
                    rules=rules,
                    annotated_frame=output,
                )
                for event_payload in frame_events:
                    job.event_number += 1
                    job.events.append((job.event_number, event_payload))
            elif should_infer and prediction.events:
                persist_events(
                    job.id,
                    prediction.events,
                    source=job.source,
                    model_name=model_name,
                    rules=rules,
                    annotated_frame=output,
                    cooldown_tracker=cooldown_tracker,
                )
                frame_events = jsonable_encoder(prediction.events)
                for event_payload in frame_events:
                    job.event_number += 1
                    job.events.append((job.event_number, event_payload))

            if should_infer and prediction.hazards:
                hazard_events = persist_hazard_alerts(
                    job.id,
                    prediction.hazards,
                    source=job.source,
                    model_name=model_name,
                    rules=rules,
                    timestamp=None if job.source == "image" else timestamp,
                    annotated_frame=output,
                    hazard_cooldown=None if job.source == "image" else hazard_cooldown,
                )
                frame_events.extend(hazard_events)
                for event_payload in hazard_events:
                    job.event_number += 1
                    job.events.append((job.event_number, event_payload))

            current_fps = index / elapsed
            eta_seconds = (
                max(0.0, (total - index) / current_fps)
                if total and total > 0 and index > 0 and current_fps > 0
                else None
            )
            progress_ratio = (
                min(1.0, index / total) if total and total > 0 else None
            )
            equipment_counts = Counter(
                det.label
                for det in prediction.detections
                if det.label != "person"
                and det.confidence
                >= threshold_for(det.label, rules["threshold"], class_thresholds)
            )
            result = {
                "frames": index,
                "total_frames": total,
                "elapsed_seconds": elapsed,
                "eta_seconds": eta_seconds,
                "progress_ratio": progress_ratio,
                "fps": current_fps,
                "latency_ms": prediction.latency_ms,
                "device": prediction.device,
                "imgsz": imgsz,
                "frame_skip": frame_skip,
                "blur_faces": blur_faces,
                "observations": dict(counts),
                "equipment_counts": dict(equipment_counts),
                "tracked_people": len(tracks),
                "people": jsonable_encoder(prediction.people),
                "detections": jsonable_encoder(prediction.detections),
                "hazards": jsonable_encoder(prediction.hazards),
                "events": frame_events if should_infer else [],
            }
            if job.source == "image":
                if not cv2.imwrite(str(folder / "result.jpg"), output):
                    raise OSError("Image annotée impossible à écrire")
                break
            if job.source == "video" or (
                job.source in {"live", "rtsp"} and rules.get("record")
            ):
                if writer is None:
                    writer = video_writer(
                        folder / "result.mp4",
                        width,
                        height,
                        fps if 0 < fps <= 240 else 30,
                    )
                writer.stdin.write(output.tobytes())
            if job.source in {"live", "rtsp"}:
                success, jpeg = cv2.imencode(
                    ".jpg", output, [cv2.IMWRITE_JPEG_QUALITY, 82]
                )
                if success:
                    job.jpeg = jpeg.tobytes()
            job.progress = result

        if writer is not None:
            writer.stdin.close()
            if writer.wait(timeout=30):
                raise ValueError("Échec de l’encodage vidéo.")
            result["recording"] = job.source in {"live", "rtsp"}
        if job.stop.is_set():
            status = "STOPPED" if job.source in {"live", "rtsp"} else "CANCELLED"
        elif result:
            status = "COMPLETED"
        else:
            err_msg = (
                camera_reader.error
                if camera_reader is not None and camera_reader.error
                else "Aucune image décodable."
            )
            result = {"error": err_msg}
            job.error = err_msg
    except ValueError as error:
        result = {"error": str(error)}
        job.error = str(error)
    except Exception:
        logger.exception("Analysis failed: %s", job.id)
        result = {"error": "Échec du traitement local."}
        job.error = result["error"]
    finally:
        if camera_reader is not None:
            camera_reader.release()
        if capture is not None:
            capture.release()
        if writer is not None and writer.poll() is None:
            writer.kill()
            writer.wait()
        if status in {"FAILED", "CANCELLED"}:
            (folder / "result.mp4").unlink(missing_ok=True)
        try:
            with transaction() as db:
                record = db.get(Analysis, job.id)
                if record is not None:
                    record.status, record.result = status, result
        finally:
            job.finished.set()
            with LOCK:
                jobs.pop(job.id, None)


def parse_results_csv(experiment_dir: Path) -> list[dict]:
    csv_path = experiment_dir / "results.csv"
    if not csv_path.is_file():
        return []
    rows = []
    try:
        with csv_path.open(newline="") as stream:
            for row in csv.DictReader(stream):
                parsed = {}
                for key, value in row.items():
                    if key is None or value is None:
                        continue
                    try:
                        num = float(value.strip())
                    except ValueError:
                        continue
                    if math.isfinite(num):
                        parsed[key.strip()] = num
                if parsed:
                    rows.append(parsed)
    except OSError:
        return []
    return rows


def _discover_new_experiment(before_dirs: set[str]) -> str | None:
    if not EXPERIMENTS.is_dir():
        return None
    candidates = [
        d
        for d in EXPERIMENTS.iterdir()
        if d.is_dir() and not d.is_symlink() and d.name not in before_dirs
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0].name


def _monitor_training(runner: TrainingRunner) -> None:
    returncode = runner.process.wait()
    experiment = runner.experiment_name or _discover_new_experiment(runner.before_dirs)
    metrics = {}
    error_message = None
    if runner.cancelled.is_set():
        status = "CANCELLED"
    elif returncode == 0:
        status = "COMPLETED"
        if experiment:
            metrics_file = EXPERIMENTS / experiment / "metrics.json"
            if metrics_file.is_file():
                try:
                    metrics = json.loads(metrics_file.read_text())
                except (OSError, ValueError):
                    pass
    else:
        status = "FAILED"
        error_message = f"Le processus d’entraînement s’est terminé avec le code {returncode}."

    try:
        runner.config_path.unlink(missing_ok=True)
    except OSError:
        pass

    try:
        with transaction() as db:
            record = db.get(TrainingJob, runner.id)
            if record is not None:
                record.status = status
                record.experiment = experiment
                record.metrics = metrics
                record.error = error_message
                record.finished_at = now()
        create_notification(
            kind="TRAINING_COMPLETED",
            severity="INFO" if status == "COMPLETED" else "WARNING",
            title=f"Entraînement {status.lower()}",
            message=(
                f"Expérience {experiment or runner.id} terminée ({status})."
            ),
        )
    finally:
        with LOCK:
            training_runners.pop(runner.id, None)


def start_training_job(config: dict) -> UUID:
    with LOCK:
        if jobs or training_runners:
            raise RuntimeError("Une tâche lourde ou un entraînement est déjà en cours.")
        LOGS.mkdir(parents=True, exist_ok=True)
        job_id = uuid4()
        log_path = LOGS / f"training-{job_id}.log"
        config_path = LOGS / f"training-{job_id}.yaml"
        base_config = {
            "model": "resources/pretrained/yolo26n.pt",
            "data": "resources/datasets/construction-ppe/dataset.yaml",
            "epochs": int(config.get("epochs", 10)),
            "imgsz": int(config.get("imgsz", 640)),
            "batch": int(config.get("batch", 8)),
            "workers": 0,
            "patience": int(config.get("patience", 20)),
            "seed": int(config.get("seed", 42)),
            "optimizer": "auto",
            "device": str(config.get("device", "auto")),
        }
        config_path.write_text(yaml.safe_dump(base_config))
        before_dirs = (
            {d.name for d in EXPERIMENTS.iterdir() if d.is_dir()}
            if EXPERIMENTS.is_dir()
            else set()
        )
        cmd = [
            sys.executable,
            "-m",
            "ai.training.train",
            "--config",
            str(config_path),
            "--device",
            base_config["device"],
        ]
        if config.get("smoke"):
            cmd.append("--smoke")

        with transaction() as db:
            db.add(
                TrainingJob(
                    id=job_id,
                    status="RUNNING",
                    config={**base_config, "smoke": bool(config.get("smoke", False))},
                    log_path=str(log_path),
                )
            )
        log_file = log_path.open("wb")
        proc = subprocess.Popen(
            cmd,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        log_file.close()
        runner = TrainingRunner(
            id=job_id,
            process=proc,
            log_path=log_path,
            config_path=config_path,
            before_dirs=before_dirs,
        )
        training_runners[job_id] = runner
        Thread(
            target=_monitor_training,
            args=(runner,),
            name=f"train-{job_id}",
            daemon=True,
        ).start()
        return job_id


def cancel_training_job(job_id: UUID) -> bool:
    with LOCK:
        runner = training_runners.get(job_id)
    if runner is None:
        return False
    runner.cancelled.set()
    try:
        os.killpg(runner.process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return True
    try:
        runner.process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(runner.process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    return True
