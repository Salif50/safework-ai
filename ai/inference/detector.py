"""Shared local YOLO26 inference, GDPR face anonymization, and annotation."""

from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from time import perf_counter

from ai.rules.compliance import (
    Assessment,
    Box,
    Compliance,
    DangerZone,
    Detection,
    HazardAlert,
    assess,
    detect_hazards,
    normalize,
    parse_zones,
)
from ai.rules.temporal_filter import TemporalFilter, Transition
from ai.training.runtime import configure, select_device


@dataclass
class FrameResult:
    detections: list[Detection]
    people: list[Assessment]
    events: list[Transition]
    latency_ms: float
    device: str
    hazards: list[HazardAlert] = field(default_factory=list)


COLORS = {
    Compliance.COMPLIANT: (78, 165, 16),
    Compliance.NON_COMPLIANT: (60, 60, 220),
    Compliance.UNKNOWN: (140, 126, 116),
    Compliance.PENDING: (20, 150, 235),
}

EQUIPMENT_COLORS = {
    "helmet": (45, 185, 235),
    "vest": (34, 197, 94),
    "gloves": (200, 130, 50),
    "boots": (168, 108, 72),
    "goggles": (192, 110, 214),
    "forklift": (55, 145, 245),
    "no_helmet": (50, 50, 225),
    "no_vest": (45, 65, 220),
    "no_gloves": (55, 80, 215),
    "no_boots": (60, 90, 210),
    "no_goggles": (65, 75, 215),
}


class Detector:
    def __init__(self, weights: Path, device: str = "auto", image_size: int = 640):
        configure()
        from ultralytics import YOLO, settings

        settings.update({"sync": False})
        self.weights = weights.resolve(strict=True)
        self.model = YOLO(str(self.weights), task="detect")
        self.raw_classes = {
            int(index): str(label) for index, label in self.model.names.items()
        }
        self.classes = sorted({normalize(label) for label in self.raw_classes.values()})
        if not {"person", "helmet", "vest", "no_helmet", "no_vest"} <= set(self.classes):
            raise ValueError(
                "The selected checkpoint does not contain required PPE classes"
            )
        self.device = select_device(device)
        self.image_size = image_size
        self.lock = Lock()

    def predict(
        self,
        frame,
        *,
        required=("helmet", "vest"),
        threshold=0.5,
        tracker=None,
        timestamp: float = 0,
        image_size: int | None = None,
        class_thresholds: dict[str, float] | None = None,
        zones: list[dict] | tuple[DangerZone, ...] | None = None,
        forklift_alerts: bool = True,
        forklift_proximity_ratio: float = 0.35,
    ) -> FrameResult:
        started = perf_counter()
        min_conf = min(
            [0.15, float(threshold), *(float(v) for v in (class_thresholds or {}).values())]
        )
        options = {
            "device": self.device,
            "imgsz": image_size or self.image_size,
            "conf": max(0.05, min_conf),
            "verbose": False,
        }
        with self.lock:
            if tracker is None:
                result = self.model.predict(frame, **options)[0]
                ids = {}
            else:
                result, ids = tracker.predict(frame, options)
            boxes = result.boxes.cpu()
            detections = [
                Detection(
                    normalize(result.names[int(category)]),
                    Box(*map(float, bounds)),
                    float(score),
                    ids.get(index),
                )
                for index, (bounds, category, score) in enumerate(
                    zip(
                        boxes.xyxy.tolist(),
                        boxes.cls.tolist(),
                        boxes.conf.tolist(),
                        strict=True,
                    )
                )
            ]
        frame_size = (
            (int(frame.shape[1]), int(frame.shape[0]))
            if hasattr(frame, "shape") and len(frame.shape) >= 2
            else None
        )
        parsed_zones = parse_zones(zones)
        people = assess(
            detections,
            required,
            threshold,
            class_thresholds=class_thresholds,
            zones=parsed_zones,
            frame_size=frame_size,
        )
        events = []
        if tracker is not None:
            people, events = tracker.temporal.update(timestamp, people)
        hazards = detect_hazards(
            detections,
            people,
            frame_size=frame_size,
            zones=parsed_zones,
            forklift_alerts=forklift_alerts,
            forklift_proximity_ratio=forklift_proximity_ratio,
            threshold=threshold,
            class_thresholds=class_thresholds,
        )
        return FrameResult(
            detections,
            people,
            events,
            (perf_counter() - started) * 1000,
            self.device,
            hazards=hazards,
        )

    def tracked(self, confirmation: float = 3):
        return Tracker(self, confirmation)


class Tracker:
    """One ByteTrack instance per source, sharing the YOLO detector."""

    def __init__(self, detector: Detector, confirmation: float):
        self.detector = detector
        self.confirmation = confirmation
        self.temporal = TemporalFilter(confirmation)
        self.tracker = self._build_tracker()

    @staticmethod
    def _build_tracker():
        from ultralytics.trackers.byte_tracker import BYTETracker
        from ultralytics.utils import YAML, IterableSimpleNamespace
        from ultralytics.utils.checks import check_yaml

        config = IterableSimpleNamespace(**YAML.load(check_yaml("bytetrack.yaml")))
        return BYTETracker(args=config)

    def reset(self) -> None:
        """Reset ByteTrack IDs and temporal state between sessions."""
        self.tracker = self._build_tracker()
        self.temporal.reset()

    def predict(self, frame, options):
        result = self.detector.model.predict(frame, **options)[0]
        boxes = result.boxes
        indices = [
            index
            for index, value in enumerate(boxes.cls.tolist())
            if normalize(result.names[int(value)]) == "person"
        ]
        tracked = self.tracker.update(boxes[indices].cpu().numpy(), frame)
        ids = {indices[int(row[-1])]: int(row[4]) for row in tracked}
        return result, ids


def anonymize_faces(canvas, detections: list[Detection], confidence: float = 0.5) -> None:
    """Apply local GDPR Gaussian blur over the upper head/face band of detected persons."""
    import cv2

    height, width = canvas.shape[:2]
    for det in detections:
        if normalize(det.label) != "person" or det.confidence < confidence:
            continue
        bw = det.box.width
        bh = det.box.height
        if bw < 8 or bh < 12:
            continue
        x1 = max(0, int(det.box.x1 + bw * 0.16))
        x2 = min(width, int(det.box.x1 + bw * 0.84))
        y1 = max(0, int(det.box.y1))
        y2 = min(height, int(det.box.y1 + bh * 0.30))
        if x2 - x1 < 4 or y2 - y1 < 4:
            continue
        roi = canvas[y1:y2, x1:x2]
        k = max(15, int(min(x2 - x1, y2 - y1) * 0.45) | 1)
        if k % 2 == 0:
            k += 1
        canvas[y1:y2, x1:x2] = cv2.GaussianBlur(roi, (k, k), 0)


def _draw_zones(canvas, zones: tuple[DangerZone, ...]) -> None:
    import cv2
    import numpy as np

    if not zones:
        return
    height, width = canvas.shape[:2]
    overlay = canvas.copy()
    for zone in zones:
        pts = np.array(
            [[int(x * width), int(y * height)] for x, y in zone.polygon],
            dtype=np.int32,
        )
        color = (45, 55, 225) if zone.alert_on_entry else (20, 155, 235)
        cv2.fillPoly(overlay, [pts], color)
        cv2.polylines(canvas, [pts], isClosed=True, color=color, thickness=2)
        cx, cy = int(pts[:, 0].mean()), int(pts[:, 1].min())
        tag = f"{zone.name}{' [INTERDIT]' if zone.alert_on_entry else ''}"
        (tw, th), baseline = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        top = max(th + 8, cy)
        cv2.rectangle(canvas, (cx - tw // 2 - 4, top - th - 6), (cx + tw // 2 + 4, top + baseline), color, -1)
        cv2.putText(
            canvas,
            tag,
            (cx - tw // 2, top - 3),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
    cv2.addWeighted(overlay, 0.18, canvas, 0.82, 0, canvas)


def annotate(
    frame,
    result: FrameResult,
    confidence: float = 0.5,
    options: dict[str, bool] | None = None,
    *,
    zones: list[dict] | tuple[DangerZone, ...] | None = None,
    blur_faces: bool = False,
):
    import cv2

    display = options or {}
    canvas = frame.copy()

    if blur_faces or display.get("blur_faces", False):
        anonymize_faces(canvas, result.detections, confidence=confidence)

    parsed_zones = parse_zones(zones)
    if parsed_zones:
        _draw_zones(canvas, parsed_zones)

    people = {person.person: person for person in result.people}
    for detection in result.detections:
        if detection.confidence < confidence:
            continue
        person = people.get(detection)
        if not display.get("equipment", True) and detection.label not in {
            "person",
            "forklift",
        }:
            continue
        color = (
            COLORS[person.state]
            if person
            else EQUIPMENT_COLORS.get(detection.label, (224, 158, 45))
        )
        bounds = detection.box
        p1, p2 = (int(bounds.x1), int(bounds.y1)), (int(bounds.x2), int(bounds.y2))
        label = []
        if display.get("classes", True):
            label.append(detection.label)
        if display.get("scores", True):
            label.append(f"{detection.confidence:.0%}")
        if person and display.get("tracking", True) and detection.track_id is not None:
            label.append(f"#{detection.track_id}")
        if person and display.get("compliance", True):
            label.append(person.state.value)
        if display.get("boxes", True):
            cv2.rectangle(canvas, p1, p2, color, 2)
        if label:
            text = " ".join(label)
            (tw, th), baseline = cv2.getTextSize(
                text, cv2.FONT_HERSHEY_SIMPLEX, 0.48, 1
            )
            top = max(th + 6, p1[1] - 4)
            cv2.rectangle(
                canvas,
                (p1[0], top - th - 6),
                (p1[0] + tw + 8, top + baseline),
                color,
                -1,
            )
            cv2.putText(
                canvas,
                text,
                (p1[0] + 4, top - 3),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )

    if result.hazards:
        banner = " | ".join(
            f"ALERTE: {h.kind.upper()}" + (f" ({h.zone})" if h.zone else "")
            for h in result.hazards[:3]
        )
        cv2.rectangle(canvas, (0, 0), (canvas.shape[1], 32), (35, 35, 215), -1)
        cv2.putText(
            canvas,
            banner[:110],
            (10, 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

    return canvas
