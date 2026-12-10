"""Associate visible protective equipment with individual detections."""

from dataclasses import dataclass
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


REGIONS = {
    "helmet": (0.05, -0.12, 0.95, 0.28),
    "goggles": (0.12, 0, 0.88, 0.30),
    "vest": (0.05, 0.15, 0.95, 0.67),
    "gloves": (-0.10, 0.26, 1.10, 0.86),
    "boots": (-0.08, 0.72, 1.08, 1.12),
}
ALIASES = {"no_goggle": "no_goggles"}


@dataclass(frozen=True)
class Box:
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def area(self) -> float:
        return max(0, self.x2 - self.x1) * max(0, self.y2 - self.y1)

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


def normalize(label: str) -> str:
    clean = label.strip().casefold().replace("-", "_").replace(" ", "_")
    return ALIASES.get(clean, clean)


def assess(
    detections: list[Detection],
    required: tuple[str, ...] = ("helmet", "vest"),
    threshold: float = 0.5,
) -> list[Assessment]:
    people = [
        d
        for d in detections
        if normalize(d.label) == "person" and d.confidence >= threshold
    ]
    evidence: dict[tuple[int, str], dict[EquipmentState, float]] = {}
    for item in detections:
        present = not normalize(item.label).startswith("no_")
        equipment = normalize(item.label).removeprefix("no_")
        if equipment not in required or equipment not in REGIONS:
            continue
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
            (coverage, index) for coverage, index in candidates if coverage >= 0.65
        ]
        if not plausible:
            continue
        best, _ = plausible[0]
        contenders = [index for score, index in plausible if best - score < 0.15]
        state = EquipmentState.PRESENT if present else EquipmentState.ABSENT
        if len(contenders) != 1 or item.confidence < threshold:
            state = EquipmentState.UNCERTAIN
        for index in contenders:
            observed = evidence.setdefault((index, equipment), {})
            observed[state] = max(observed.get(state, 0.0), item.confidence)

    assessments = []
    for index, person in enumerate(people):
        states = {}
        for equipment in required:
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
        statuses = {value.state for value in states.values()}
        state = Compliance.UNKNOWN
        if EquipmentState.ABSENT in statuses:
            state = Compliance.NON_COMPLIANT
        elif statuses <= {EquipmentState.PRESENT}:
            state = Compliance.COMPLIANT
        assessments.append(Assessment(person, states, state))
    return assessments
