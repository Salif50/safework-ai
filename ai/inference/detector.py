"""Shared local YOLO26 inference, GDPR face anonymization, and annotation."""

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from threading import Lock
from time import perf_counter

from ai.rules.compliance import (
    CORE_PPE,
    Assessment,
    Box,
    Compliance,
    DangerZone,
    Detection,
    EquipmentState,
    HazardAlert,
    assess,
    detect_hazards,
    normalize,
    parse_zones,
    threshold_for,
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


# High-contrast BGR colors shared across bounding boxes, pills, and HUD swatches.
COLORS = {
    Compliance.COMPLIANT: (74, 163, 22),       # Emerald #16A34A
    Compliance.NON_COMPLIANT: (38, 38, 220),   # Crimson #DC2626
    Compliance.UNKNOWN: (130, 118, 108),       # Slate #6C7682
    Compliance.PENDING: (11, 158, 245),        # Amber #F59E0B
}

EQUIPMENT_COLORS = {
    "helmet": (233, 165, 14),       # Sky Cyan #0EA5E9
    "vest": (74, 163, 22),          # Emerald #16A34A
    "gloves": (234, 51, 147),       # Vivid Violet #9333EA
    "boots": (6, 119, 217),         # Warm Amber #D97706
    "goggles": (136, 148, 13),      # Bright Teal #0D9488
    "forklift": (12, 88, 234),      # Vivid Orange #EA580C
    "no_helmet": (38, 38, 220),     # Crimson #DC2626
    "no_vest": (38, 38, 220),
    "no_gloves": (48, 52, 225),
    "no_boots": (48, 52, 225),
    "no_goggles": (48, 52, 225),
}

LABELS: dict[str, dict[str, str]] = {
    "fr": {
        "person": "Travailleur",
        "helmet": "Casque",
        "vest": "Gilet",
        "gloves": "Gants",
        "boots": "Chaussures",
        "goggles": "Lunettes",
        "forklift": "Chariot élévateur",
        "no_helmet": "Sans casque",
        "no_vest": "Sans gilet",
        "no_gloves": "Sans gants",
        "no_boots": "Sans chaussures",
        "no_goggles": "Sans lunettes",
    },
    "en": {
        "person": "Worker",
        "helmet": "Helmet",
        "vest": "Vest",
        "gloves": "Gloves",
        "boots": "Boots",
        "goggles": "Goggles",
        "forklift": "Forklift",
        "no_helmet": "No helmet",
        "no_vest": "No vest",
        "no_gloves": "No gloves",
        "no_boots": "No boots",
        "no_goggles": "No goggles",
    },
}

COMPLIANCE_LABELS: dict[str, dict[Compliance, str]] = {
    "fr": {
        Compliance.COMPLIANT: "Conforme",
        Compliance.NON_COMPLIANT: "Non conforme",
        Compliance.PENDING: "Vérification",
        Compliance.UNKNOWN: "Partiel",
    },
    "en": {
        Compliance.COMPLIANT: "Compliant",
        Compliance.NON_COMPLIANT: "Non-compliant",
        Compliance.PENDING: "Verifying",
        Compliance.UNKNOWN: "Partial",
    },
}

_FONT_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
)


@lru_cache(maxsize=16)
def _load_font(size: int):
    from PIL import ImageFont

    for candidate in _FONT_CANDIDATES:
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def localized_label(key: str, language: str = "fr") -> str:
    lang = "en" if str(language).lower().startswith("en") else "fr"
    norm = normalize(key)
    return LABELS[lang].get(norm, key)


def localized_compliance(state: Compliance, language: str = "fr") -> str:
    lang = "en" if str(language).lower().startswith("en") else "fr"
    return COMPLIANCE_LABELS[lang].get(state, state.value)


def _bgr_to_rgb(color: tuple[int, int, int]) -> tuple[int, int, int]:
    return (color[2], color[1], color[0])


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
        augment: bool = False,
    ) -> FrameResult:
        started = perf_counter()
        min_conf = min(
            [0.15, float(threshold), *(float(v) for v in (class_thresholds or {}).values())]
        )
        options = {
            "device": self.device,
            "imgsz": image_size or self.image_size,
            "conf": max(0.05, min_conf),
            "iou": 0.55,
            "augment": bool(augment) and tracker is None,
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


def _draw_zones(
    canvas, zones: tuple[DangerZone, ...], language: str = "fr"
) -> list[tuple[int, int, str, tuple[int, int, int]]]:
    import cv2
    import numpy as np

    if not zones:
        return []
    lang = "en" if str(language).lower().startswith("en") else "fr"
    height, width = canvas.shape[:2]
    overlay = canvas.copy()
    zone_tags: list[tuple[int, int, str, tuple[int, int, int]]] = []
    for zone in zones:
        pts = np.array(
            [[int(x * width), int(y * height)] for x, y in zone.polygon],
            dtype=np.int32,
        )
        color = (38, 38, 220) if zone.alert_on_entry else (11, 158, 245)
        cv2.fillPoly(overlay, [pts], color)
        cv2.polylines(canvas, [pts], isClosed=True, color=color, thickness=2)
        cx, cy = int(pts[:, 0].mean()), int(pts[:, 1].min())
        suffix = (
            (" [INTERDIT]" if lang == "fr" else " [RESTRICTED]")
            if zone.alert_on_entry
            else ""
        )
        zone_tags.append((cx, cy, f"{zone.name}{suffix}", color))
    cv2.addWeighted(overlay, 0.18, canvas, 0.82, 0, canvas)
    return zone_tags


def _draw_corner_box(
    canvas,
    p1: tuple[int, int],
    p2: tuple[int, int],
    color: tuple[int, int, int],
    thickness: int = 2,
) -> None:
    import cv2

    x1, y1 = p1
    x2, y2 = p2
    cv2.rectangle(canvas, p1, p2, color, max(1, thickness - 1))
    corner = max(8, min(22, int(min(x2 - x1, y2 - y1) * 0.18)))
    t = thickness + 1
    cv2.line(canvas, (x1, y1), (x1 + corner, y1), color, t)
    cv2.line(canvas, (x1, y1), (x1, y1 + corner), color, t)
    cv2.line(canvas, (x2, y1), (x2 - corner, y1), color, t)
    cv2.line(canvas, (x2, y1), (x2, y1 + corner), color, t)
    cv2.line(canvas, (x1, y2), (x1 + corner, y2), color, t)
    cv2.line(canvas, (x1, y2), (x1, y2 - corner), color, t)
    cv2.line(canvas, (x2, y2), (x2 - corner, y2), color, t)
    cv2.line(canvas, (x2, y2), (x2, y2 - corner), color, t)


def _rects_overlap(
    a: tuple[int, int, int, int], b: tuple[int, int, int, int], pad: int = 2
) -> bool:
    return not (
        a[2] + pad <= b[0]
        or b[2] + pad <= a[0]
        or a[3] + pad <= b[1]
        or b[3] + pad <= a[1]
    )


def _draw_pill(
    draw,
    x: int,
    y: int,
    text: str,
    bg_rgb: tuple[int, int, int],
    font,
    img_w: int,
    img_h: int,
    *,
    fg_rgb: tuple[int, int, int] = (255, 255, 255),
    pad_x: int = 6,
    pad_y: int = 3,
    anchor_bottom: bool = True,
    placed: list[tuple[int, int, int, int]] | None = None,
    min_y: int = 2,
) -> tuple[int, int, int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    box_w = tw + pad_x * 2
    box_h = th + pad_y * 2
    x1 = max(2, min(x, img_w - box_w - 2))
    if anchor_bottom:
        y2 = max(min_y + box_h, min(y, img_h - 2))
        y1 = y2 - box_h
    else:
        y1 = max(min_y, min(y, img_h - box_h - 2))
        y2 = y1 + box_h

    rect = (x1, y1, x1 + box_w, y2)
    if placed is not None:
        step = box_h + 3
        for attempt in range(8):
            if not any(_rects_overlap(rect, existing) for existing in placed):
                break
            # Alternate nudging up, down, and slightly right to avoid covering adjacent labels
            direction = -1 if attempt % 2 == 0 else 1
            mult = (attempt // 2) + 1
            ny1 = y1 + direction * step * mult
            if min_y <= ny1 <= img_h - box_h - 2:
                rect = (x1, ny1, x1 + box_w, ny1 + box_h)
            else:
                nx1 = max(2, min(x1 + 24 * mult, img_w - box_w - 2))
                rect = (nx1, y1, nx1 + box_w, y1 + box_h)
        placed.append(rect)

    x1, y1, x2, y2 = rect
    draw.rounded_rectangle([x1, y1, x2, y2], radius=4, fill=bg_rgb)
    draw.text((x1 + pad_x - bbox[0], y1 + pad_y - bbox[1]), text, fill=fg_rgb, font=font)
    return rect


def annotate(
    frame,
    result: FrameResult,
    confidence: float = 0.5,
    options: dict[str, bool] | None = None,
    *,
    zones: list[dict] | tuple[DangerZone, ...] | None = None,
    blur_faces: bool = False,
    language: str = "fr",
    class_thresholds: dict[str, float] | None = None,
):
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw

    lang = "en" if str(language).lower().startswith("en") else "fr"
    display = options or {}
    canvas = frame.copy()
    height, width = canvas.shape[:2]

    if blur_faces or display.get("blur_faces", False):
        anonymize_faces(canvas, result.detections, confidence=confidence)

    parsed_zones = parse_zones(zones)
    zone_tags = _draw_zones(canvas, parsed_zones, language=lang) if parsed_zones else []

    people_map = {person.person: person for person in result.people}
    person_index_map = {
        person.person: idx for idx, person in enumerate(result.people, start=1)
    }

    # Draw subtle colored translucent tint inside PPE boxes first so every
    # identified item stands out clearly with its own color.
    tint_overlay = canvas.copy()
    drew_tint = False
    visible_detections: list[Detection] = []
    ppe_counts: dict[str, int] = {}

    for detection in result.detections:
        eff_thresh = threshold_for(detection.label, confidence, class_thresholds)
        if detection.confidence < eff_thresh:
            continue
        is_person = detection in people_map or detection.label == "person"
        if not display.get("equipment", True) and detection.label not in {
            "person",
            "forklift",
        }:
            continue
        visible_detections.append(detection)
        if detection.label in CORE_PPE:
            ppe_counts[detection.label] = ppe_counts.get(detection.label, 0) + 1
        if display.get("boxes", True) and not is_person:
            color = EQUIPMENT_COLORS.get(detection.label, (224, 158, 45))
            b = detection.box
            p1 = (max(0, int(b.x1)), max(0, int(b.y1)))
            p2 = (min(width - 1, int(b.x2)), min(height - 1, int(b.y2)))
            if p2[0] > p1[0] and p2[1] > p1[1]:
                cv2.rectangle(tint_overlay, p1, p2, color, -1)
                drew_tint = True

    if drew_tint:
        cv2.addWeighted(tint_overlay, 0.14, canvas, 0.86, 0, canvas)

    # Draw crisp bounding boxes (workers first, PPE on top so small items stay sharp).
    if display.get("boxes", True):
        for detection in visible_detections:
            person = people_map.get(detection)
            b = detection.box
            p1 = (max(0, int(b.x1)), max(0, int(b.y1)))
            p2 = (min(width - 1, int(b.x2)), min(height - 1, int(b.y2)))
            if person:
                _draw_corner_box(canvas, p1, p2, COLORS[person.state], thickness=2)
        for detection in visible_detections:
            if detection in people_map or detection.label == "person":
                continue
            color = EQUIPMENT_COLORS.get(detection.label, (224, 158, 45))
            b = detection.box
            p1 = (max(0, int(b.x1)), max(0, int(b.y1)))
            p2 = (min(width - 1, int(b.x2)), min(height - 1, int(b.y2)))
            thickness = 3 if detection.label.startswith("no_") else 2
            cv2.rectangle(canvas, p1, p2, color, thickness)

    # Render crisp UTF-8 bilingual HUD bar + color-coded pills using Pillow.
    hud_height = max(32, min(42, int(height * 0.055))) if height >= 220 else 28
    # Translucent dark HUD background strip at the top of the frame
    hud_overlay = canvas.copy()
    cv2.rectangle(hud_overlay, (0, 0), (width, hud_height), (20, 24, 34), -1)
    cv2.addWeighted(hud_overlay, 0.78, canvas, 0.22, 0, canvas)

    pil_img = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil_img)

    base_font_size = max(12, min(17, int(min(width, height) * 0.022)))
    small_font_size = max(11, base_font_size - 2)
    font = _load_font(base_font_size)
    small_font = _load_font(small_font_size)

    # 1. Draw zone tags in active language
    placed_pills: list[tuple[int, int, int, int]] = []
    min_pill_y = hud_height + 4
    for cx, cy, tag, bgr in zone_tags:
        _draw_pill(
            draw,
            cx - 40,
            max(hud_height + 24, cy),
            tag,
            _bgr_to_rgb(bgr),
            small_font,
            width,
            height,
            placed=placed_pills,
            min_y=min_pill_y,
        )

    # 2. Draw localized label pills (workers first so their headers sit neatly above,
    #    then PPE labels with automatic collision avoidance so nothing overlaps).
    ordered_detections = sorted(
        visible_detections,
        key=lambda d: (0 if d in people_map else 1, d.box.y1),
    )
    for detection in ordered_detections:
        person = people_map.get(detection)
        color_bgr = (
            COLORS[person.state]
            if person
            else EQUIPMENT_COLORS.get(detection.label, (224, 158, 45))
        )
        color_rgb = _bgr_to_rgb(color_bgr)
        b = detection.box
        x1, y1, y2 = int(b.x1), int(b.y1), int(b.y2)

        parts: list[str] = []
        if display.get("classes", True):
            parts.append(localized_label(detection.label, lang))
        if person and display.get("tracking", True):
            if detection.track_id is not None:
                parts.append(f"#{detection.track_id}")
            else:
                parts.append(f"#{person_index_map.get(detection, 1)}")
        if person and display.get("compliance", True):
            parts.append(f"· {localized_compliance(person.state, lang)}")
        if display.get("scores", True):
            parts.append(f"{detection.confidence:.0%}")

        if parts:
            text = " ".join(parts)
            # Place worker headers slightly higher so helmet/goggle pills fit cleanly below
            pill_y = max(hud_height + 22, y1 - (6 if person else 2))
            _draw_pill(
                draw,
                x1,
                pill_y,
                text,
                color_rgb,
                font if person else small_font,
                width,
                height,
                anchor_bottom=True,
                placed=placed_pills,
                min_y=min_pill_y,
            )

        # Draw per-worker localized equipment strip (present + missing) at bottom of person box
        if person and display.get("compliance", True):
            combined = {**person.equipment, **person.observed}
            missing = [
                localized_label(eq, lang)
                for eq, ev in person.equipment.items()
                if ev.state == EquipmentState.ABSENT
            ]
            worn = [
                localized_label(eq, lang)
                for eq in CORE_PPE
                if eq in combined and combined[eq].state == EquipmentState.PRESENT
            ]
            if missing:
                prefix = "! Manque : " if lang == "fr" else "! Missing: "
                strip = prefix + ", ".join(missing)
                _draw_pill(
                    draw,
                    x1,
                    min(height - 4, y2 + 18),
                    strip,
                    (220, 38, 38),
                    small_font,
                    width,
                    height,
                    anchor_bottom=True,
                    placed=placed_pills,
                    min_y=min_pill_y,
                )
            elif worn:
                strip = "OK · " + ", ".join(worn)
                _draw_pill(
                    draw,
                    x1,
                    min(height - 4, y2 + 18),
                    strip,
                    (22, 130, 68),
                    small_font,
                    width,
                    height,
                    anchor_bottom=True,
                    placed=placed_pills,
                    min_y=min_pill_y,
                )

    # 3. Top Bilingual HUD Bar: overall verdict + color-coded PPE legend counts
    total_people = len(result.people)
    compliant_n = sum(1 for p in result.people if p.state == Compliance.COMPLIANT)
    non_compliant_n = sum(
        1 for p in result.people if p.state == Compliance.NON_COMPLIANT
    )
    pending_n = sum(1 for p in result.people if p.state == Compliance.PENDING)

    if result.hazards:
        h = result.hazards[0]
        if h.kind == "forklift_proximity":
            status_text = (
                "DANGER · Proximité chariot"
                if lang == "fr"
                else "DANGER · Forklift proximity"
            )
        else:
            zone_name = f" ({h.zone})" if h.zone else ""
            status_text = (
                f"DANGER · Intrusion zone{zone_name}"
                if lang == "fr"
                else f"DANGER · Zone intrusion{zone_name}"
            )
        status_rgb = (220, 38, 38)
    elif non_compliant_n > 0:
        status_text = (
            f"NON CONFORME · {non_compliant_n}/{total_people}"
            if lang == "fr"
            else f"NON-COMPLIANT · {non_compliant_n}/{total_people}"
        )
        status_rgb = (220, 38, 38)
    elif pending_n > 0:
        status_text = (
            f"VÉRIFICATION · {pending_n}/{total_people}"
            if lang == "fr"
            else f"VERIFYING · {pending_n}/{total_people}"
        )
        status_rgb = (217, 119, 6)
    elif total_people > 0 and compliant_n == total_people:
        status_text = (
            f"CONFORME · {compliant_n}/{total_people}"
            if lang == "fr"
            else f"COMPLIANT · {compliant_n}/{total_people}"
        )
        status_rgb = (22, 163, 74)
    elif total_people > 0:
        status_text = (
            f"ANALYSE · {total_people} travailleur(s)"
            if lang == "fr"
            else f"ANALYSIS · {total_people} worker(s)"
        )
        status_rgb = (59, 130, 246)
    else:
        status_text = (
            "AUCUNE PERSONNE DÉTECTÉE"
            if lang == "fr"
            else "NO WORKERS DETECTED"
        )
        status_rgb = (100, 116, 139)

    box_rect = _draw_pill(
        draw,
        8,
        max(4, (hud_height - small_font_size - 8) // 2),
        status_text,
        status_rgb,
        small_font,
        width,
        hud_height + 4,
        pad_x=8,
        pad_y=3,
        anchor_bottom=False,
    )
    cursor_x = box_rect[2] + 12

    # Draw color-coded swatches for all 5 core PPE elements detected on this frame
    for eq in CORE_PPE:
        cnt = ppe_counts.get(eq, 0)
        if cnt == 0:
            continue
        item_label = f"{localized_label(eq, lang)}: {cnt}"
        eq_rgb = _bgr_to_rgb(EQUIPMENT_COLORS[eq])
        tb = draw.textbbox((0, 0), item_label, font=small_font)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        if cursor_x + tw + 24 > width - 6:
            break
        cy = hud_height // 2
        draw.ellipse([cursor_x, cy - 5, cursor_x + 10, cy + 5], fill=eq_rgb)
        draw.text(
            (cursor_x + 14, cy - th // 2 - tb[1]),
            item_label,
            fill=(241, 245, 249),
            font=small_font,
        )
        cursor_x += tw + 26

    return cv2.cvtColor(np.asarray(pil_img), cv2.COLOR_RGB2BGR)
