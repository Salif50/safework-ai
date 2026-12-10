"""Associate visible protective equipment with individual detections and spatial hazards."""

import math
from dataclasses import dataclass, field
from enum import StrEnum


class EquipmentState(StrEnum):
    PRESENT = "PRESENT"
    ABSENT = "ABSENT"
    NOT_VISIBLE = "NOT_VISIBLE"
    UNCERTAIN = "UNCERTAIN"


class Compliance(StrEnum):
    COMPLIANT = "COMPLIANT"
    NON_COMPLIANT = "NON_COMPLIANT"
    UNKNOWN = "UNKNOWN"
    PENDING = "PENDING"


CORE_PPE: tuple[str, ...] = ("helmet", "vest", "gloves", "boots", "goggles")

# Calibrated per-class defaults for small-object PPE recall without sacrificing precision.
DEFAULT_CLASS_THRESHOLDS: dict[str, float] = {
    "person": 0.40,
    "helmet": 0.40,
    "no_helmet": 0.40,
    "vest": 0.40,
    "no_vest": 0.40,
    "gloves": 0.30,
    "no_gloves": 0.32,
    "boots": 0.30,
    "no_boots": 0.32,
    "goggles": 0.28,
    "no_goggles": 0.30,
    "forklift": 0.40,
}

REGIONS = {
    "helmet": (-0.04, -0.15, 1.04, 0.32),
    "goggles": (0.04, -0.04, 0.96, 0.34),
    "vest": (-0.04, 0.12, 1.04, 0.74),
    "gloves": (-0.22, 0.20, 1.22, 0.94),
    "boots": (-0.15, 0.66, 1.15, 1.16),
}
MIN_COVERAGE = {
    "helmet": 0.55,
    "goggles": 0.50,
    "vest": 0.55,
    "gloves": 0.42,
    "boots": 0.45,
}
ALIASES = {
    "no_goggle": "no_goggles",
    "goggle": "goggles",
    "glove": "gloves",
    "boot": "boots",
    "hardhat": "helmet",
    "no_hardhat": "no_helmet",
    "safety_vest": "vest",
    "no_safety_vest": "no_vest",
}


@dataclass(frozen=True)
class Box:
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x1 + self.x2) / 2.0, (self.y1 + self.y2) / 2.0)

    @property
    def feet(self) -> tuple[float, float]:
        return ((self.x1 + self.x2) / 2.0, self.y2)

    @property
    def diagonal(self) -> float:
        return math.hypot(self.width, self.height)

    def relative(self, region: tuple[float, float, float, float]) -> "Box":
        width, height = self.x2 - self.x1, self.y2 - self.y1
        x1, y1, x2, y2 = region
        return Box(
            self.x1 + width * x1,
            self.y1 + height * y1,
            self.x1 + width * x2,
            self.y1 + height * y2,
        )

    def fraction_inside(self, other: "Box") -> float:
        overlap = Box(
            max(self.x1, other.x1),
            max(self.y1, other.y1),
            min(self.x2, other.x2),
            min(self.y2, other.y2),
        )
        return overlap.area / self.area if self.area else 0.0

    def edge_distance(self, other: "Box") -> float:
        dx = max(0.0, max(self.x1 - other.x2, other.x1 - self.x2))
        dy = max(0.0, max(self.y1 - other.y2, other.y1 - self.y2))
        return math.hypot(dx, dy)


@dataclass(frozen=True)
class Detection:
    label: str
    box: Box
    confidence: float
    track_id: int | None = None


@dataclass(frozen=True)
class Evidence:
    state: EquipmentState
    confidence: float | None = None


@dataclass(frozen=True)
class Assessment:
    person: Detection
    equipment: dict[str, Evidence]
    state: Compliance
    observed: dict[str, Evidence] = field(default_factory=dict)


@dataclass(frozen=True)
class DangerZone:
    """Normalized polygon [0..1, 0..1] defining an exclusion or extra-PPE area."""

    name: str
    polygon: tuple[tuple[float, float], ...]
    required: tuple[str, ...] = ()
    alert_on_entry: bool = False


@dataclass(frozen=True)
class HazardAlert:
    kind: str  # "forklift_proximity" | "zone_intrusion"
    person_index: int
    track_id: int | None
    confidence: float
    zone: str | None = None
    distance_ratio: float | None = None
    detail: str = ""


def normalize(label: str) -> str:
    clean = label.strip().casefold().replace("-", "_").replace(" ", "_")
    return ALIASES.get(clean, clean)


def point_in_polygon(
    x: float, y: float, polygon: tuple[tuple[float, float], ...] | list[tuple[float, float]]
) -> bool:
    """Ray-casting point-in-polygon check for 2D polygons with >= 3 vertices."""
    n = len(polygon)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        intersects = ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def parse_zones(raw_zones: list[dict] | tuple[DangerZone, ...] | None) -> tuple[DangerZone, ...]:
    """Convert serialized rule zone dicts into validated DangerZone instances."""
    if not raw_zones:
        return ()
    parsed: list[DangerZone] = []
    for item in raw_zones:
        if isinstance(item, DangerZone):
            if len(item.polygon) >= 3:
                parsed.append(item)
            continue
        if not isinstance(item, dict):
            continue
        pts = item.get("polygon") or []
        if not isinstance(pts, list) or len(pts) < 3:
            continue
        coords: list[tuple[float, float]] = []
        for pt in pts:
            if isinstance(pt, (list, tuple)) and len(pt) == 2:
                try:
                    x, y = float(pt[0]), float(pt[1])
                except (TypeError, ValueError):
                    continue
                coords.append((max(0.0, min(1.0, x)), max(0.0, min(1.0, y))))
        if len(coords) < 3:
            continue
        req = tuple(
            normalize(str(eq))
            for eq in (item.get("required") or [])
            if normalize(str(eq)) in REGIONS
        )
        parsed.append(
            DangerZone(
                name=str(item.get("name") or "Zone")[:80],
                polygon=tuple(coords),
                required=req,
                alert_on_entry=bool(item.get("alert_on_entry", False)),
            )
        )
    return tuple(parsed)


def _person_in_zone(
    box: Box, zone: DangerZone, frame_width: int, frame_height: int
) -> bool:
    if frame_width <= 0 or frame_height <= 0:
        return False
    fx, fy = box.feet
    cx, cy = box.center
    return point_in_polygon(
        fx / frame_width, fy / frame_height, zone.polygon
    ) or point_in_polygon(cx / frame_width, cy / frame_height, zone.polygon)


def threshold_for(
    label: str, default: float, class_thresholds: dict[str, float] | None
) -> float:
    if not class_thresholds:
        return default
    norm = normalize(label)
    if norm in class_thresholds:
        return float(class_thresholds[norm])
    stripped = norm.removeprefix("no_")
    if stripped in class_thresholds:
        return float(class_thresholds[stripped])
    return default


def _threshold_for(
    label: str, default: float, class_thresholds: dict[str, float] | None
) -> float:
    return threshold_for(label, default, class_thresholds)


def assess(
    detections: list[Detection],
    required: tuple[str, ...] = ("helmet", "vest"),
    threshold: float = 0.5,
    *,
    class_thresholds: dict[str, float] | None = None,
    zones: tuple[DangerZone, ...] = (),
    frame_size: tuple[int, int] | None = None,
) -> list[Assessment]:
    person_threshold = _threshold_for("person", threshold, class_thresholds)
    people = [
        d
        for d in detections
        if normalize(d.label) == "person" and d.confidence >= person_threshold
    ]

    # Compute effective required PPE per person (global + any zone they occupy)
    person_required: list[tuple[str, ...]] = []
    all_required = set(required)
    for person in people:
        effective = list(required)
        if zones and frame_size is not None:
            fw, fh = frame_size
            for zone in zones:
                if zone.required and _person_in_zone(person.box, zone, fw, fh):
                    for eq in zone.required:
                        if eq not in effective:
                            effective.append(eq)
                            all_required.add(eq)
        person_required.append(tuple(effective))

    evidence: dict[tuple[int, str], dict[EquipmentState, float]] = {}
    for item in detections:
        norm = normalize(item.label)
        present = not norm.startswith("no_")
        equipment = norm.removeprefix("no_")
        if equipment not in REGIONS:
            continue
        item_threshold = _threshold_for(norm, threshold, class_thresholds)
        min_cov = MIN_COVERAGE.get(equipment, 0.55)
        candidates = sorted(
            (
                (
                    item.box.fraction_inside(person.box.relative(REGIONS[equipment])),
                    index,
                )
                for index, person in enumerate(people)
            ),
            reverse=True,
        )
        plausible = [
            (coverage, index) for coverage, index in candidates if coverage >= min_cov
        ]
        if not plausible:
            continue
        best, _ = plausible[0]
        contenders = [index for score, index in plausible if best - score < 0.15]
        state = EquipmentState.PRESENT if present else EquipmentState.ABSENT
        if len(contenders) != 1 or item.confidence < item_threshold:
            state = EquipmentState.UNCERTAIN
        for index in contenders:
            observed = evidence.setdefault((index, equipment), {})
            observed[state] = max(observed.get(state, 0.0), item.confidence)

    assessments = []
    for index, person in enumerate(people):
        states = {}
        for equipment in person_required[index]:
            observed = evidence.get((index, equipment), {})
            positive = observed.get(EquipmentState.PRESENT)
            negative = observed.get(EquipmentState.ABSENT)
            if positive is not None and negative is None:
                states[equipment] = Evidence(EquipmentState.PRESENT, positive)
            elif negative is not None and len(observed) == 1:
                states[equipment] = Evidence(EquipmentState.ABSENT, negative)
            elif observed:
                states[equipment] = Evidence(
                    EquipmentState.UNCERTAIN, max(observed.values())
                )
            else:
                states[equipment] = Evidence(EquipmentState.NOT_VISIBLE)

        # Also capture all 5 core PPE elements visibly identified on this worker
        observed_all: dict[str, Evidence] = {}
        for equipment in CORE_PPE:
            obs = evidence.get((index, equipment), {})
            if not obs:
                continue
            positive = obs.get(EquipmentState.PRESENT)
            negative = obs.get(EquipmentState.ABSENT)
            if positive is not None and negative is None:
                observed_all[equipment] = Evidence(EquipmentState.PRESENT, positive)
            elif negative is not None and len(obs) == 1:
                observed_all[equipment] = Evidence(EquipmentState.ABSENT, negative)
            else:
                observed_all[equipment] = Evidence(
                    EquipmentState.UNCERTAIN, max(obs.values())
                )

        statuses = {value.state for value in states.values()}
        state = Compliance.UNKNOWN
        if EquipmentState.ABSENT in statuses:
            state = Compliance.NON_COMPLIANT
        elif statuses <= {EquipmentState.PRESENT}:
            state = Compliance.COMPLIANT
        assessments.append(Assessment(person, states, state, observed=observed_all))
    return assessments


def detect_hazards(
    detections: list[Detection],
    assessments: list[Assessment],
    *,
    frame_size: tuple[int, int] | None = None,
    zones: tuple[DangerZone, ...] = (),
    forklift_alerts: bool = True,
    forklift_proximity_ratio: float = 0.35,
    threshold: float = 0.5,
    class_thresholds: dict[str, float] | None = None,
) -> list[HazardAlert]:
    """Detect spatial hazards: worker–forklift proximity and restricted zone intrusion."""
    alerts: list[HazardAlert] = []

    if forklift_alerts and assessments:
        forklift_threshold = _threshold_for("forklift", threshold, class_thresholds)
        forklifts = [
            d
            for d in detections
            if normalize(d.label) == "forklift" and d.confidence >= forklift_threshold
        ]
        for idx, assessment in enumerate(assessments, start=1):
            pbox = assessment.person.box
            closest_ratio: float | None = None
            closest_conf = 0.0
            for fk in forklifts:
                scale = max(fk.box.diagonal, pbox.diagonal, 1.0)
                ratio = pbox.edge_distance(fk.box) / scale
                if ratio <= forklift_proximity_ratio and (
                    closest_ratio is None or ratio < closest_ratio
                ):
                    closest_ratio = ratio
                    closest_conf = min(assessment.person.confidence, fk.confidence)
            if closest_ratio is not None:
                alerts.append(
                    HazardAlert(
                        kind="forklift_proximity",
                        person_index=idx,
                        track_id=assessment.person.track_id,
                        confidence=closest_conf,
                        distance_ratio=round(closest_ratio, 3),
                        detail=(
                            f"Proximité chariot élévateur détectée "
                            f"(distance relative {closest_ratio:.2f})."
                        ),
                    )
                )

    if zones and frame_size is not None and assessments:
        fw, fh = frame_size
        for zone in zones:
            if not zone.alert_on_entry:
                continue
            for idx, assessment in enumerate(assessments, start=1):
                if _person_in_zone(assessment.person.box, zone, fw, fh):
                    alerts.append(
                        HazardAlert(
                            kind="zone_intrusion",
                            person_index=idx,
                            track_id=assessment.person.track_id,
                            confidence=assessment.person.confidence,
                            zone=zone.name,
                            detail=f"Entrée en zone interdite : {zone.name}.",
                        )
                    )

    return alerts
