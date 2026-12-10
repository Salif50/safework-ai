"""Session-local confirmation and deduplication for tracked PPE violations."""

from dataclasses import dataclass, replace
from uuid import UUID, uuid4

from ai.rules.compliance import Assessment, Compliance, EquipmentState


@dataclass(frozen=True)
class Transition:
    id: UUID
    track_id: int
    equipment: str
    started_at: float
    timestamp: float
    confidence: float
    resolved: bool = False


@dataclass
class Observation:
    since: float
    last: float
    incident: Transition | None = None


class TemporalFilter:
    def __init__(self, confirmation_seconds: float = 3, max_gap_seconds: float = 1):
        self.confirmation_seconds = confirmation_seconds
        self.max_gap_seconds = max_gap_seconds
        self.pending: dict[tuple[int, str], Observation] = {}
        self.last_time = -1.0

    def reset(self) -> None:
        """Clear pending and active incident state between sessions."""
        self.pending.clear()
        self.last_time = -1.0

    def update(
        self, timestamp: float, assessments: list[Assessment]
    ) -> tuple[list[Assessment], list[Transition]]:
        if timestamp < self.last_time:
            raise ValueError("Frame timestamps must be monotonic")
        self.last_time = timestamp
        updated = []
        transitions = []
        for key, observation in list(self.pending.items()):
            if (
                observation.incident is None
                and timestamp - observation.last > self.max_gap_seconds
            ):
                del self.pending[key]
        for assessment in assessments:
            track = assessment.person.track_id
            confirmed = False
            if track is not None:
                for equipment, evidence in assessment.equipment.items():
                    key = (track, equipment)
                    observation = self.pending.get(key)
                    if evidence.state == EquipmentState.PRESENT and observation:
                        if observation.incident is not None:
                            transitions.append(
                                replace(
                                    observation.incident,
                                    timestamp=timestamp,
                                    resolved=True,
                                )
                            )
                        del self.pending[key]
                    elif evidence.state == EquipmentState.ABSENT:
                        observation = self.pending.setdefault(
                            key, Observation(timestamp, timestamp)
                        )
                        observation.last = timestamp
                        if (
                            observation.incident is None
                            and timestamp - observation.since
                            >= self.confirmation_seconds
                        ):
                            observation.incident = Transition(
                                uuid4(),
                                track,
                                equipment,
                                observation.since,
                                timestamp,
                                evidence.confidence or 0.0,
                            )
                            transitions.append(observation.incident)
                        confirmed |= observation.incident is not None
                    elif observation and observation.incident is None:
                        del self.pending[key]
            if assessment.state == Compliance.NON_COMPLIANT and not confirmed:
                assessment = replace(assessment, state=Compliance.PENDING)
            updated.append(assessment)
        return updated, transitions
