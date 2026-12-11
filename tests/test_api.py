"""Backend API integration tests using an isolated temporary SQLite database.

Exercises REST validation, security guards, persistence, notifications,
safety profiles, incidents lifecycle, exports (CSV/PDF/JSON), and model checks.
"""

import socket
import threading
import time
from pathlib import Path
from uuid import uuid4

import pytest
import requests
import uvicorn
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app import database, main, worker


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def api_server(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("safework_api")
    db_file = tmp / "test.db"
    storage_dir = tmp / "sessions"
    storage_dir.mkdir()

    test_engine = create_engine(
        f"sqlite:///{db_file}", connect_args={"check_same_thread": False}
    )
    database.Base.metadata.create_all(test_engine)
    test_tx = sessionmaker(test_engine, expire_on_commit=False).begin

    orig_db_tx = database.transaction
    orig_main_tx = main.transaction
    orig_worker_tx = worker.transaction
    orig_main_storage = main.STORAGE
    orig_worker_storage = worker.STORAGE
    orig_selected = worker.selected

    database.transaction = test_tx
    main.transaction = test_tx
    worker.transaction = test_tx
    main.STORAGE = storage_dir
    worker.STORAGE = storage_dir
    # Point weights to a non-existent file initially to test unavailable-model behavior cleanly
    worker.selected = (tmp / "missing.pt", "configured")

    port = _free_port()
    config = uvicorn.Config(
        main.app, host="127.0.0.1", port=port, log_level="warning"
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base = f"http://127.0.0.1:{port}/api/v1"
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            if requests.get(f"{base}/health", timeout=1).status_code == 200:
                break
        except requests.RequestException:
            time.sleep(0.1)

    yield {"base": base, "storage": storage_dir, "tx": test_tx}

    server.should_exit = True
    thread.join(timeout=5)
    database.transaction = orig_db_tx
    main.transaction = orig_main_tx
    worker.transaction = orig_worker_tx
    main.STORAGE = orig_main_storage
    worker.STORAGE = orig_worker_storage
    worker.selected = orig_selected


def test_health_and_system_endpoints(api_server):
    base = api_server["base"]
    health = requests.get(f"{base}/health", timeout=5)
    assert health.status_code == 200
    payload = health.json()
    assert payload["database"] is True
    assert payload["weights_available"] is False

    info = requests.get(f"{base}/system/info", timeout=5)
    assert info.status_code == 200
    assert "python" in info.json()

    devices = requests.get(f"{base}/system/devices", timeout=5)
    assert devices.status_code == 200
    assert devices.json()["selected"] in {"mps", "cuda", "cpu", "0"}


def test_scenario_14_model_unavailable_returns_503(api_server):
    base = api_server["base"]
    res = requests.post(
        f"{base}/analysis/images",
        files={"file": ("sample.jpg", b"\xff\xd8\xff\xd9")},
        data={
            "threshold": "0.5",
            "imgsz": "640",
            "annotation": '{"boxes":true,"scores":true,"classes":true,"tracking":false,"equipment":true,"compliance":true}',
        },
        timeout=5,
    )
    assert res.status_code == 503

    res_vid = requests.post(
        f"{base}/analysis/videos",
        files={"file": ("sample.mp4", b"0000")},
        data={"threshold": "0.5", "imgsz": "640", "frame_skip": "1"},
        timeout=5,
    )
    assert res_vid.status_code == 503


def test_security_rejects_foreign_origin_and_path_traversal(api_server):
    base = api_server["base"]
    bad_origin = requests.patch(
        f"{base}/safety-rules",
        headers={"Origin": "https://evil.example"},
        json={
            "required": ["helmet"],
            "threshold": 0.5,
            "confirmation_seconds": 3,
        },
        timeout=5,
    )
    assert bad_origin.status_code == 403

    bad_model = requests.post(f"{base}/models/..%2F..%2Fetc/activate", timeout=5)
    assert bad_model.status_code in {400, 404}

    bad_artifact = requests.get(
        f"{base}/models/experiments/test/artifacts/..%2Fsecret.txt", timeout=5
    )
    assert bad_artifact.status_code == 404


def test_safety_rules_and_custom_profiles_crud(api_server):
    base = api_server["base"]
    initial = requests.get(f"{base}/safety-rules", timeout=5)
    assert initial.status_code == 200
    assert "helmet" in initial.json()["required"]

    updated = requests.patch(
        f"{base}/safety-rules",
        json={
            "required": ["helmet", "vest", "goggles"],
            "threshold": 0.6,
            "confirmation_seconds": 4,
            "cooldown_seconds": 15,
            "severity": {
                "helmet": "CRITICAL",
                "vest": "WARNING",
                "goggles": "CRITICAL",
                "gloves": "WARNING",
                "boots": "INFO",
            },
        },
        timeout=5,
    )
    assert updated.status_code == 200
    assert updated.json()["threshold"] == 0.6

    created = requests.post(
        f"{base}/safety-rules/profiles",
        json={
            "name": "Zone Grue Test",
            "description": "Profil de test",
            "config": updated.json(),
        },
        timeout=5,
    )
    assert created.status_code == 201
    profile_id = created.json()["id"]

    profiles = requests.get(f"{base}/safety-rules/profiles", timeout=5).json()
    assert "construction" in profiles
    assert profile_id in profiles
    assert profiles[profile_id]["builtin"] is False

    deleted = requests.delete(f"{base}/safety-rules/profiles/{profile_id}", timeout=5)
    assert deleted.status_code == 204


def test_incidents_notifications_and_reports_lifecycle(api_server):
    base = api_server["base"]
    session_id = uuid4()
    incident_id = uuid4()
    notif_id = uuid4()

    with api_server["tx"]() as db:
        db.add(
            database.Analysis(
                id=session_id,
                source="video",
                status="COMPLETED",
                name="chantier-test.mp4",
                model="best.pt",
                config={
                    "required": ["helmet", "vest"],
                    "threshold": 0.5,
                    "confirmation_seconds": 3,
                },
                result={
                    "frames": 100,
                    "fps": 25.0,
                    "latency_ms": 20.1,
                    "device": "mps",
                    "observations": {
                        "COMPLIANT": 8,
                        "NON_COMPLIANT": 2,
                        "UNKNOWN": 2,
                        "PENDING": 0,
                    },
                },
            )
        )
        db.add(
            database.Incident(
                id=incident_id,
                analysis_id=session_id,
                equipment="helmet",
                status="OPEN",
                comment="",
                evidence={
                    "track_id": 7,
                    "timestamp": 12.5,
                    "confidence": 0.91,
                    "severity": "CRITICAL",
                    "source": "video",
                    "model": "best.pt",
                    "snapshot": False,
                },
            )
        )
        db.add(
            database.Notification(
                id=notif_id,
                incident_id=incident_id,
                analysis_id=session_id,
                kind="INCIDENT_CREATED",
                severity="CRITICAL",
                title="Violation confirmée · helmet",
                message="Test notification",
                read=False,
            )
        )

    # Overview excludes UNKNOWN from compliance denominator: 8 / (8 + 2) = 0.8
    overview = requests.get(f"{base}/analytics/overview", timeout=5).json()
    assert overview["compliance_rate"] == pytest.approx(0.8)
    assert overview["indeterminate_ratio"] == pytest.approx(2 / 12)
    assert overview["open_incidents"] == 1

    # Notifications unread -> mark read -> 0 unread
    notifs = requests.get(f"{base}/notifications", timeout=5).json()
    assert notifs["unread_count"] == 1
    assert (
        requests.patch(f"{base}/notifications/{notif_id}/read", timeout=5).status_code
        == 200
    )
    assert (
        requests.get(f"{base}/notifications", timeout=5).json()["unread_count"] == 0
    )

    # Incident filtering & X-Total-Count
    filtered = requests.get(
        f"{base}/incidents?equipment=helmet&status=OPEN", timeout=5
    )
    assert filtered.status_code == 200
    assert filtered.headers["X-Total-Count"] == "1"
    assert filtered.json()[0]["id"] == str(incident_id)

    # Cannot archive OPEN incident
    assert (
        requests.delete(f"{base}/incidents/{incident_id}", timeout=5).status_code
        == 409
    )

    # Resolve incident then archive
    patched = requests.patch(
        f"{base}/incidents/{incident_id}",
        json={"status": "RESOLVED", "comment": "Casque remis par le chef d’équipe"},
        timeout=5,
    )
    assert patched.status_code == 200
    assert patched.json()["resolved_at"] is not None

    # Reports CSV, PDF, JSON
    for fmt, ctype in [
        ("json", "application/json"),
        ("csv", "text/csv"),
        ("pdf", "application/pdf"),
    ]:
        rep = requests.get(
            f"{base}/reports/sessions/{session_id}?format={fmt}", timeout=10
        )
        assert rep.status_code == 200
        assert ctype in rep.headers["content-type"]
        assert len(rep.content) > 20

    inc_pdf = requests.get(f"{base}/reports/incidents?format=pdf", timeout=10)
    assert inc_pdf.status_code == 200
    assert inc_pdf.content.startswith(b"%PDF")

    assert (
        requests.delete(f"{base}/incidents/{incident_id}", timeout=5).status_code
        == 204
    )


def test_models_catalog_lists_evaluated_checkpoint_when_present(api_server):
    base = api_server["base"]
    res = requests.get(f"{base}/models", timeout=5)
    assert res.status_code == 200
    items = res.json()
    if Path("storage/models/best.pt").is_file() and Path(
        "storage/models/evaluated.json"
    ).is_file():
        assert any(item["id"] == "evaluated" for item in items)


def test_static_image_absent_ppe_persists_incidents_for_overview_and_pdf(api_server):
    from ai.rules.compliance import Box, Detection, assess

    base = api_server["base"]
    session_id = uuid4()
    people = assess(
        [
            Detection("person", Box(10, 10, 90, 190), 0.96),
            Detection("no_helmet", Box(35, 10, 62, 34), 0.92),
            Detection("vest", Box(26, 46, 76, 112), 0.95),
            Detection("person", Box(120, 10, 200, 190), 0.94),
            Detection("helmet", Box(145, 10, 172, 34), 0.91),
            # person 2 vest is NOT_VISIBLE -> must NOT create an incident
        ],
        required=("helmet", "vest"),
        threshold=0.5,
    )
    with api_server["tx"]() as db:
        db.add(
            database.Analysis(
                id=session_id,
                source="image",
                status="COMPLETED",
                name="chantier-photo.jpg",
                model="best.pt",
                config={
                    "required": ["helmet", "vest"],
                    "threshold": 0.5,
                    "confirmation_seconds": 3,
                },
                result={
                    "frames": 1,
                    "latency_ms": 18.0,
                    "device": "mps",
                    "observations": {"NON_COMPLIANT": 1, "UNKNOWN": 1},
                },
            )
        )

    recorded = worker.persist_image_incidents(
        session_id,
        people,
        model_name="best.pt",
        rules={"required": ["helmet", "vest"], "threshold": 0.5},
        annotated_frame=None,
    )
    assert len(recorded) == 1
    assert recorded[0]["equipment"] == "helmet"
    assert recorded[0]["observation_type"] == "point_in_time"
    assert recorded[0]["track_id"] is None

    overview = requests.get(f"{base}/analytics/overview", timeout=5).json()
    assert overview["incidents"] >= 1
    assert overview["open_incidents"] >= 1
    assert any(
        inc["analysis_id"] == str(session_id) and inc["equipment"] == "helmet"
        for inc in overview["recent_incidents"]
    )

    session = requests.get(f"{base}/sessions/{session_id}", timeout=5).json()
    assert len(session["incidents"]) == 1

    pdf_res = requests.get(
        f"{base}/reports/sessions/{session_id}?format=pdf", timeout=10
    )
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")


def test_advanced_rules_rtsp_validation_session_history_and_active_learning(
    api_server, tmp_path
):
    import io
    import zipfile

    from PIL import Image as PilImage

    base = api_server["base"]

    # 1. Advanced safety rules with GDPR blur, forklift alerts, class thresholds & ROI zones
    rule_res = requests.patch(
        f"{base}/safety-rules",
        json={
            "required": ["helmet", "vest"],
            "threshold": 0.5,
            "confirmation_seconds": 3,
            "cooldown_seconds": 10,
            "blur_faces": True,
            "forklift_alerts": True,
            "forklift_proximity_ratio": 0.4,
            "class_thresholds": {"no_goggles": 0.3},
            "zones": [
                {
                    "name": "Zone Grue",
                    "polygon": [[0.1, 0.1], [0.5, 0.1], [0.5, 0.9], [0.1, 0.9]],
                    "required": ["goggles"],
                    "alert_on_entry": True,
                }
            ],
        },
        timeout=5,
    )
    assert rule_res.status_code == 200
    saved = rule_res.json()
    assert saved["blur_faces"] is True
    assert saved["class_thresholds"]["no_goggles"] == pytest.approx(0.3)
    assert len(saved["zones"]) == 1

    # 2. RTSP URL validation rejects file:// scheme
    orig_selected = worker.selected
    fake_weights = tmp_path / "dummy.pt"
    fake_weights.write_bytes(b"placeholder")
    worker.selected = (fake_weights, "configured")
    try:
        bad_rtsp = requests.post(
            f"{base}/live/sessions",
            json={"rtsp_url": "file:///etc/passwd"},
            timeout=5,
        )
        assert bad_rtsp.status_code == 422
    finally:
        worker.selected = orig_selected

    # 3. Session History listing & Active Learning export to YOLO ZIP
    al_session = uuid4()
    al_inc = uuid4()
    session_dir = api_server["storage"] / str(al_session)
    session_dir.mkdir(parents=True, exist_ok=True)
    PilImage.new("RGB", (320, 240), color=(120, 140, 160)).save(
        session_dir / "original.jpg", format="JPEG"
    )
    with api_server["tx"]() as db:
        db.add(
            database.Analysis(
                id=al_session,
                source="image",
                status="COMPLETED",
                name="hard-negative.jpg",
                model="best.pt",
                config={"required": ["helmet", "vest"], "threshold": 0.5},
                result={
                    "frames": 1,
                    "latency_ms": 14.2,
                    "device": "cpu",
                    "observations": {"NON_COMPLIANT": 1},
                    "detections": [
                        {
                            "label": "person",
                            "box": {"x1": 20, "y1": 20, "x2": 120, "y2": 220},
                            "confidence": 0.91,
                        },
                        {
                            "label": "no_helmet",
                            "box": {"x1": 45, "y1": 20, "x2": 90, "y2": 55},
                            "confidence": 0.78,
                        },
                    ],
                },
            )
        )
        db.add(
            database.Incident(
                id=al_inc,
                analysis_id=al_session,
                equipment="helmet",
                status="FALSE_POSITIVE",
                comment="Casque blanc masqué par le contre-jour",
                evidence={"confidence": 0.78, "severity": "CRITICAL"},
            )
        )

    history = requests.get(f"{base}/sessions?source=image&query=hard-negative", timeout=5)
    assert history.status_code == 200
    assert int(history.headers["X-Total-Count"]) >= 1
    assert any(row["id"] == str(al_session) and row["incident_count"] == 1 for row in history.json())

    orig_al_root = main.ACTIVE_LEARNING_ROOT
    main.ACTIVE_LEARNING_ROOT = (tmp_path / "active_learning").resolve()
    try:
        summary = requests.get(f"{base}/active-learning/summary", timeout=5)
        assert summary.status_code == 200
        assert summary.json()["counts"]["FALSE_POSITIVE"] >= 1

        exported = requests.post(
            f"{base}/active-learning/export",
            json={"statuses": ["FALSE_POSITIVE"]},
            timeout=10,
        )
        assert exported.status_code == 201
        export_id = exported.json()["export_id"]
        assert exported.json()["samples"] >= 1

        dl = requests.get(f"{base}/active-learning/download/{export_id}", timeout=10)
        assert dl.status_code == 200
        with zipfile.ZipFile(io.BytesIO(dl.content)) as zf:
            names = set(zf.namelist())
            assert "dataset.yaml" in names
            assert "review_manifest.json" in names
            assert any(n.startswith("images/train/") and n.endswith(".jpg") for n in names)
            assert any(n.startswith("labels/train/") and n.endswith(".txt") for n in names)
    finally:
        main.ACTIVE_LEARNING_ROOT = orig_al_root

    # Bilingual PDF reports (FR & EN)
    pdf_fr = requests.get(
        f"{base}/reports/sessions/{al_session}?format=pdf&lang=fr", timeout=5
    )
    assert pdf_fr.status_code == 200
    assert pdf_fr.content.startswith(b"%PDF")
    pdf_en = requests.get(
        f"{base}/reports/sessions/{al_session}?format=pdf&lang=en", timeout=5
    )
    assert pdf_en.status_code == 200
    assert pdf_en.content.startswith(b"%PDF")
    inc_pdf_en = requests.get(
        f"{base}/reports/incidents?format=pdf&lang=en", timeout=5
    )
    assert inc_pdf_en.status_code == 200
    assert inc_pdf_en.content.startswith(b"%PDF")

    # Delete finished session cleanly
    assert requests.delete(f"{base}/sessions/{al_session}", timeout=5).status_code == 204


def test_bilingual_session_verdict():
    from backend.app.routers.incidents import _session_verdict

    compliant_session = {
        "status": "COMPLETED",
        "incidents": [],
        "result": {"people": [{"state": "COMPLIANT"}, {"state": "COMPLIANT"}]},
    }
    assert "Conforme" in _session_verdict(compliant_session, "fr")
    assert "Compliant" in _session_verdict(compliant_session, "en")

    violation_session = {
        "status": "COMPLETED",
        "incidents": [{"equipment": "helmet"}, {"equipment": "forklift_proximity"}],
        "result": {"people": [{"state": "NON_COMPLIANT"}]},
    }
    verdict_fr = _session_verdict(violation_session, "fr")
    verdict_en = _session_verdict(violation_session, "en")
    assert "Casque" in verdict_fr and "chariot" in verdict_fr
    assert "Helmet" in verdict_en and "Forklift" in verdict_en


def test_bounded_camera_reader_survives_macos_warmup_empty_reads(monkeypatch):
    import numpy as np

    from backend.app import worker

    class FlakyWarmupCapture:
        def __init__(self):
            self.calls = 0
            self.released = False

        def isOpened(self):
            return True

        def set(self, *_args):
            return True

        def get(self, *_args):
            return 30.0

        def read(self):
            self.calls += 1
            if self.calls <= 6:
                return False, None
            return True, np.zeros((48, 64, 3), dtype=np.uint8)

        def release(self):
            self.released = True

    fake_cap = FlakyWarmupCapture()
    monkeypatch.setattr(
        worker.BoundedCameraReader,
        "_open",
        lambda self, cv2, *, force_default_backend=False: fake_cap,
    )
    reader = worker.BoundedCameraReader(0, maxsize=2)
    try:
        ok, frame = reader.read(timeout=2.0)
        assert ok is True
        assert frame is not None and frame.shape == (48, 64, 3)
        assert reader.fps == 30.0
        assert reader.error is None
    finally:
        reader.release()
    assert fake_cap.released




