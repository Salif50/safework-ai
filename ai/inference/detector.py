"""Shared local YOLO26 inference and annotation."""

from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from time import perf_counter

from ai.rules.compliance import (
    Assessment,
    Box,
    Compliance,
    Detection,
    assess,
    normalize,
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
    ) -> FrameResult:
        started = perf_counter()
        options = {
            "device": self.device,
            "imgsz": image_size or self.image_size,
            "conf": min(0.15, threshold),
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
        people = assess(detections, required, threshold)
        events = []
        if tracker is not None:
            people, events = tracker.temporal.update(timestamp, people)
        return FrameResult(
            detections, people, events, (perf_counter() - started) * 1000, self.device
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


def annotate(
    frame,
    result: FrameResult,
    confidence: float = 0.5,
    options: dict[str, bool] | None = None,
):
    import cv2

    display = options or {}
    canvas = frame.copy()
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
    return canvas
