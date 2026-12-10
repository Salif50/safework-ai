"""Synthetic unit tests for PPE association, compliance states, and temporal filtering.

Note: These tests validate deterministic rule logic with synthetic detections and
do not substitute for field validation on real construction footage.
"""

from ai.rules.compliance import (
    Box,
    Compliance,
    DangerZone,
    Detection,
    EquipmentState,
    assess,
    detect_hazards,
    normalize,
)
from ai.rules.temporal_filter import TemporalFilter

PERSON = Detection("Person", Box(10, 10, 90, 190), 0.99, 1)
HELMET = Detection("helmet", Box(35, 9, 60, 30), 0.95)
VEST = Detection("vest", Box(27, 46, 76, 110), 0.98)
NO_HELMET = Detection("no_helmet", Box(37, 11, 60, 32), 0.95)
NO_VEST = Detection("no_vest", Box(28, 48, 75, 108), 0.93)


def test_class_normalization():
    assert normalize("Person") == "person"
    assert normalize("no_goggle") == "no_goggles"
    assert normalize("No-Helmet") == "no_helmet"
    assert normalize("  VEST ") == "vest"


# Scenario 1: Person with helmet and vest -> COMPLIANT
def test_scenario_1_person_with_helmet_and_vest():
    result = assess([PERSON, HELMET, VEST])
    assert len(result) == 1
    assert result[0].state == Compliance.COMPLIANT
    assert result[0].equipment["helmet"].state == EquipmentState.PRESENT
    assert result[0].equipment["vest"].state == EquipmentState.PRESENT


# Scenario 2: Person without helmet -> NON_COMPLIANT
def test_scenario_2_person_without_helmet():
    result = assess([PERSON, NO_HELMET, VEST])
    assert result[0].state == Compliance.NON_COMPLIANT
    assert result[0].equipment["helmet"].state == EquipmentState.ABSENT
    assert result[0].equipment["vest"].state == EquipmentState.PRESENT


# Scenario 3: Person without vest -> NON_COMPLIANT
def test_scenario_3_person_without_vest():
    result = assess([PERSON, HELMET, NO_VEST])
    assert result[0].state == Compliance.NON_COMPLIANT
    assert result[0].equipment["helmet"].state == EquipmentState.PRESENT
    assert result[0].equipment["vest"].state == EquipmentState.ABSENT


# Scenario 4: Person without any required PPE -> NON_COMPLIANT
def test_scenario_4_person_without_any_ppe():
    result = assess([PERSON, NO_HELMET, NO_VEST])
    assert result[0].state == Compliance.NON_COMPLIANT
    assert result[0].equipment["helmet"].state == EquipmentState.ABSENT
    assert result[0].equipment["vest"].state == EquipmentState.ABSENT


# Scenario 5: Multiple distinct people -> independent compliance
def test_scenario_5_multiple_people():
    person2 = Detection("Person", Box(210, 10, 290, 190), 0.97, 2)
    no_helmet2 = Detection("no_helmet", Box(235, 11, 260, 32), 0.94)
    vest2 = Detection("vest", Box(225, 48, 275, 112), 0.96)
    result = assess([PERSON, HELMET, VEST, person2, no_helmet2, vest2])
    assert len(result) == 2
    assert result[0].state == Compliance.COMPLIANT
    assert result[1].state == Compliance.NON_COMPLIANT


# Scenario 6: Helmet held in hand does not count as worn
def test_scenario_6_equipment_in_hand_does_not_count():
    handheld = Detection("helmet", Box(60, 88, 85, 120), 0.99)
    assessment = assess([PERSON, handheld, VEST])[0]
    assert assessment.equipment["helmet"].state == EquipmentState.NOT_VISIBLE
    assert assessment.state == Compliance.UNKNOWN


# Scenario 7: Helmet placed nearby on a table does not make person compliant
def test_scenario_7_equipment_nearby_on_table():
    table_helmet = Detection("helmet", Box(120, 140, 148, 165), 0.99)
    assessment = assess([PERSON, table_helmet, VEST])[0]
    assert assessment.equipment["helmet"].state == EquipmentState.NOT_VISIBLE
    assert assessment.state == Compliance.UNKNOWN


# Scenario 8: Partially visible person (missing unobserved PPE -> NOT_VISIBLE, not ABSENT)
def test_scenario_8_partially_visible_person():
    partial = Detection("Person", Box(10, 120, 90, 200), 0.88, 3)
    helmet_visible = Detection("helmet", Box(35, 119, 60, 138), 0.92)
    assessment = assess([partial, helmet_visible])[0]
    assert assessment.equipment["helmet"].state == EquipmentState.PRESENT
    assert assessment.equipment["vest"].state == EquipmentState.NOT_VISIBLE
    assert assessment.state == Compliance.UNKNOWN


# Scenario 9: Person from behind with goggles required -> goggles not visible -> UNKNOWN
def test_scenario_9_person_from_behind_unobserved_equipment():
    assessment = assess(
        [PERSON, HELMET, VEST], required=("helmet", "vest", "goggles")
    )[0]
    assert assessment.equipment["goggles"].state == EquipmentState.NOT_VISIBLE
    assert assessment.state == Compliance.UNKNOWN


# Scenario 10: Image with no person -> no aggregate observation
def test_scenario_10_no_person_means_no_aggregate_observation():
    assert assess([HELMET, VEST]) == []


# Scenario 11: Low light / low confidence detections -> UNCERTAIN / UNKNOWN
def test_scenario_11_low_confidence_is_indeterminate():
    low_score = Detection("no_helmet", NO_HELMET.box, 0.3)
    entry = assess([PERSON, VEST, low_score], threshold=0.5)[0]
    assert entry.equipment["helmet"].state == EquipmentState.UNCERTAIN
    assert entry.state == Compliance.UNKNOWN


# Contradictory predictions (both helmet and no_helmet on same person) -> UNKNOWN
def test_contradictions_are_indeterminate():
    entry = assess([PERSON, HELMET, NO_HELMET, VEST])[0]
    assert entry.equipment["helmet"].state == EquipmentState.UNCERTAIN
    assert entry.state == Compliance.UNKNOWN


# Overlapping people -> ambiguous equipment attachment -> UNCERTAIN
def test_ambiguous_attachment_is_unknown():
    other = Detection("person", Box(12, 10, 91, 191), 0.99, 2)
    people = assess([PERSON, other, HELMET])
    assert all(
        person.equipment["helmet"].state == EquipmentState.UNCERTAIN
        for person in people
    )


# Scenarios 15, 16, 17: Temporary tracking loss, persistent violation, resolved violation
def test_scenarios_16_17_persistent_violation_and_resolution():
    temporal = TemporalFilter(confirmation_seconds=2)
    violation = assess([PERSON, NO_HELMET, VEST])
    assert temporal.update(0, violation)[0][0].state == Compliance.PENDING
    assert temporal.update(1, violation)[1] == []
    assessments, opened = temporal.update(2, violation)
    assert assessments[0].state == Compliance.NON_COMPLIANT
    assert len(opened) == 1
    # Deduplication: subsequent frames do not open duplicate incidents
    assert temporal.update(3, violation)[1] == []
    # Temporary disappearance does not close confirmed incident prematurely
    assert temporal.update(4, assess([PERSON]))[1] == []
    # Resolution on positive evidence
    _, closed = temporal.update(5, assess([PERSON, HELMET, VEST]))
    assert len(closed) == 1
    assert closed[0].id == opened[0].id
    assert closed[0].resolved


def test_scenario_15_interrupted_sequence_does_not_confirm():
    temporal = TemporalFilter(confirmation_seconds=2, max_gap_seconds=1)
    absent = assess([PERSON, NO_HELMET, VEST])
    temporal.update(0, absent)
    temporal.update(0.5, assess([PERSON, VEST]))
    assert temporal.update(2.5, absent)[1] == []
    assert temporal.update(3.0, absent)[1] == []
    assert temporal.update(4.0, absent)[1] == []
    assert len(temporal.update(4.5, absent)[1]) == 1


def test_temporal_filter_reset_clears_state():
    temporal = TemporalFilter(confirmation_seconds=1)
    absent = assess([PERSON, NO_HELMET, VEST])
    temporal.update(0, absent)
    temporal.update(1, absent)
    assert temporal.pending
    temporal.reset()
    assert not temporal.pending
    assert temporal.last_time == -1.0
    # Monotonic clock starts fresh at t=0
    assert temporal.update(0, absent)[1] == []


def test_untracked_observation_cannot_create_a_temporal_incident():
    person = Detection("Person", PERSON.box, PERSON.confidence)
    frame = assess([person, NO_HELMET, VEST])
    temporal = TemporalFilter(confirmation_seconds=0)
    entries, events = temporal.update(5, frame)
    assert entries[0].state == Compliance.PENDING
    assert events == []


def test_brief_single_frame_flicker_does_not_reset_pending_violation():
    temporal = TemporalFilter(confirmation_seconds=2, max_gap_seconds=1)
    absent = assess([PERSON, NO_HELMET, VEST])
    flicker = assess([PERSON, VEST])  # helmet temporarily NOT_VISIBLE
    temporal.update(0.0, absent)
    temporal.update(1.0, absent)
    # 0.2s flicker within max_gap_seconds must not erase the pending timer
    assert temporal.update(1.2, flicker)[1] == []
    assert temporal.update(1.4, absent)[1] == []
    assessments, opened = temporal.update(2.0, absent)
    assert assessments[0].state == Compliance.NON_COMPLIANT
    assert len(opened) == 1


def test_per_class_threshold_supports_sensitive_classes():
    low_no_goggles = Detection("no_goggle", Box(35, 16, 62, 34), 0.35)
    # Under global 0.50 threshold it is UNCERTAIN
    default_res = assess(
        [PERSON, HELMET, VEST, low_no_goggles],
        required=("helmet", "vest", "goggles"),
        threshold=0.5,
    )[0]
    assert default_res.equipment["goggles"].state == EquipmentState.UNCERTAIN

    # With class-specific threshold 0.30 for no_goggles it becomes ABSENT
    tuned_res = assess(
        [PERSON, HELMET, VEST, low_no_goggles],
        required=("helmet", "vest", "goggles"),
        threshold=0.5,
        class_thresholds={"no_goggles": 0.30},
    )[0]
    assert tuned_res.equipment["goggles"].state == EquipmentState.ABSENT
    assert tuned_res.state == Compliance.NON_COMPLIANT


def test_danger_zone_extra_ppe_and_intrusion_and_forklift_proximity():
    zone = DangerZone(
        name="Zone Grue",
        polygon=((0.0, 0.0), (0.5, 0.0), (0.5, 1.0), (0.0, 1.0)),
        required=("goggles",),
        alert_on_entry=True,
    )
    forklift_near = Detection("forklift", Box(95, 40, 210, 190), 0.92)
    forklift_far = Detection("forklift", Box(700, 40, 820, 190), 0.92)

    people = assess(
        [PERSON, HELMET, VEST, forklift_near],
        required=("helmet", "vest"),
        threshold=0.5,
        zones=(zone,),
        frame_size=(1000, 500),
    )
    assert "goggles" in people[0].equipment

    hazards_near = detect_hazards(
        [PERSON, HELMET, VEST, forklift_near],
        people,
        frame_size=(1000, 500),
        zones=(zone,),
        forklift_alerts=True,
        forklift_proximity_ratio=0.35,
    )
    kinds = {h.kind for h in hazards_near}
    assert "forklift_proximity" in kinds
    assert "zone_intrusion" in kinds

    hazards_far = detect_hazards(
        [PERSON, HELMET, VEST, forklift_far],
        people,
        frame_size=(1000, 500),
        zones=(),
        forklift_alerts=True,
        forklift_proximity_ratio=0.35,
    )
    assert hazards_far == []


def test_gdpr_anonymize_faces_blurs_head_region_only():
    import numpy as np

    from ai.inference.detector import anonymize_faces

    frame = np.zeros((300, 300, 3), dtype=np.uint8)
    # High-frequency checkerboard inside head & torso
    frame[::2, ::2] = 255
    before_head_var = float(frame[15:55, 30:70].var())
    before_bg_copy = frame[220:280, 220:280].copy()

    anonymize_faces(frame, [PERSON], confidence=0.5)
    after_head_var = float(frame[15:55, 30:70].var())
    assert after_head_var < before_head_var * 0.25
    assert np.array_equal(frame[220:280, 220:280], before_bg_copy)


def test_all_five_core_ppe_are_observed_and_bilingual_annotations_render():
    import numpy as np

    from ai.inference.detector import (
        FrameResult,
        annotate,
        localized_compliance,
        localized_label,
    )

    goggles = Detection("goggles", Box(36, 18, 62, 34), 0.34)
    gloves = Detection("gloves", Box(6, 95, 25, 130), 0.35)
    boots = Detection("boots", Box(25, 155, 70, 192), 0.38)
    detections = [PERSON, HELMET, VEST, goggles, gloves, boots]

    # Even when only helmet & vest are required, all 5 core PPE are observed with tuned thresholds
    tuned = {"goggles": 0.28, "gloves": 0.30, "boots": 0.30}
    people = assess(
        detections, required=("helmet", "vest"), threshold=0.5, class_thresholds=tuned
    )
    assert len(people) == 1
    assert people[0].state == Compliance.COMPLIANT
    for eq in ("helmet", "vest", "gloves", "boots", "goggles"):
        assert eq in people[0].observed
        assert people[0].observed[eq].state == EquipmentState.PRESENT

    # Verify localized FR / EN labels replace raw parameter names
    assert localized_label("helmet", "fr") == "Casque"
    assert localized_label("vest", "fr") == "Gilet"
    assert localized_label("gloves", "fr") == "Gants"
    assert localized_label("boots", "fr") == "Chaussures"
    assert localized_label("goggles", "fr") == "Lunettes"
    assert localized_label("no_goggles", "fr") == "Sans lunettes"
    assert localized_label("boots", "en") == "Boots"
    assert localized_compliance(Compliance.NON_COMPLIANT, "fr") == "Non conforme"
    assert localized_compliance(Compliance.NON_COMPLIANT, "en") == "Non-compliant"

    # Verify Pillow bilingual annotation renders cleanly for both FR and EN
    frame = np.full((320, 480, 3), 200, dtype=np.uint8)
    result = FrameResult(detections=detections, people=people, events=[], latency_ms=10.0, device="cpu")
    out_fr = annotate(frame, result, 0.5, language="fr", class_thresholds=tuned)
    out_en = annotate(frame, result, 0.5, language="en", class_thresholds=tuned)
    assert out_fr.shape == frame.shape
    assert out_en.shape == frame.shape
    assert not np.array_equal(out_fr, out_en)



