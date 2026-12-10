"""Export reviewed SafeWork AI incidents into a local YOLO Active Learning dataset."""

from __future__ import annotations

import json
import shutil
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import yaml
from PIL import Image

# Matches Construction-PPE class IDs (resources/datasets/construction-ppe/dataset.yaml)
CLASS_NAMES = {
    0: "helmet",
    1: "gloves",
    2: "vest",
    3: "boots",
    4: "goggles",
    5: "Person",
    6: "no_helmet",
    7: "no_goggle",
    8: "no_gloves",
    9: "no_boots",
    10: "forklift",
    11: "no_vest",
}

NORMALIZED_TO_ID = {
    "helmet": 0,
    "gloves": 1,
    "vest": 2,
    "boots": 3,
    "goggles": 4,
    "person": 5,
    "no_helmet": 6,
    "no_goggle": 7,
    "no_goggles": 7,
    "no_gloves": 8,
    "no_boots": 9,
    "forklift": 10,
    "no_vest": 11,
}


def _find_source_image(session_dir: Path, incident_id: str) -> tuple[Path | None, bool]:
    """Prefer original unannotated media when available; otherwise fall back to snapshot."""
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        original = session_dir / f"original{ext}"
        if original.is_file():
            return original, True
    snapshot = session_dir / "incidents" / f"{incident_id}.jpg"
    if snapshot.is_file():
        return snapshot, False
    result_img = session_dir / "result.jpg"
    if result_img.is_file():
        return result_img, False
    return None, False


def _detections_to_yolo_lines(detections: list[dict], width: int, height: int) -> list[str]:
    if width <= 0 or height <= 0:
        return []
    lines: list[str] = []
    for det in detections:
        label = str(det.get("label", "")).strip().casefold().replace("-", "_").replace(" ", "_")
        class_id = NORMALIZED_TO_ID.get(label)
        box = det.get("box") or {}
        if class_id is None or not isinstance(box, dict):
            continue
        try:
            x1 = max(0.0, min(float(width), float(box["x1"])))
            y1 = max(0.0, min(float(height), float(box["y1"])))
            x2 = max(0.0, min(float(width), float(box["x2"])))
            y2 = max(0.0, min(float(height), float(box["y2"])))
        except (KeyError, TypeError, ValueError):
            continue
        bw = (x2 - x1) / width
        bh = (y2 - y1) / height
        if bw <= 1e-5 or bh <= 1e-5:
            continue
        cx = ((x1 + x2) / 2.0) / width
        cy = ((y1 + y2) / 2.0) / height
        lines.append(f"{class_id} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
    return lines


def export_active_learning_bundle(
    items: list[dict],
    *,
    sessions_root: Path,
    export_root: Path,
) -> dict:
    """Create a self-contained YOLO dataset directory and ZIP from reviewed incidents."""
    export_id = datetime.now(UTC).strftime("al-%Y%m%dT%H%M%SZ")
    bundle_dir = export_root / export_id
    images_dir = bundle_dir / "images" / "train"
    labels_dir = bundle_dir / "labels" / "train"
    images_dir.mkdir(parents=True, exist_ok=True)
    labels_dir.mkdir(parents=True, exist_ok=True)

    manifest_entries: list[dict] = []
    seen_stems: set[str] = set()
    exported_count = 0

    for item in items:
        incident_id = str(item["id"])
        session_id = str(item["analysis_id"])
        session_dir = sessions_root / session_id
        src_path, is_original = _find_source_image(session_dir, incident_id)
        if src_path is None:
            continue

        stem = f"{session_id[:8]}_{incident_id[:8]}"
        if stem in seen_stems:
            continue
        seen_stems.add(stem)

        dst_img = images_dir / f"{stem}.jpg"
        try:
            with Image.open(src_path) as img:
                rgb = img.convert("RGB")
                width, height = rgb.size
                rgb.save(dst_img, format="JPEG", quality=92)
        except OSError:
            continue

        detections = item.get("detections") or []
        label_lines = _detections_to_yolo_lines(detections, width, height)
        (labels_dir / f"{stem}.txt").write_text(
            "\n".join(label_lines) + ("\n" if label_lines else ""),
            encoding="utf-8",
        )
        manifest_entries.append(
            {
                "sample": stem,
                "image": f"images/train/{stem}.jpg",
                "label": f"labels/train/{stem}.txt",
                "is_original_unannotated": is_original,
                "incident_id": incident_id,
                "analysis_id": session_id,
                "equipment": item.get("equipment"),
                "status": item.get("status"),
                "comment": item.get("comment", ""),
                "pre_labels_count": len(label_lines),
            }
        )
        exported_count += 1

    dataset_yaml = {
        "path": str(bundle_dir.resolve()),
        "train": "images/train",
        "val": "images/train",
        "names": CLASS_NAMES,
    }
    (bundle_dir / "dataset.yaml").write_text(
        yaml.safe_dump(dataset_yaml, sort_keys=False), encoding="utf-8"
    )
    summary = {
        "export_id": export_id,
        "created_at": datetime.now(UTC).isoformat(),
        "samples": exported_count,
        "false_positives": sum(
            1 for entry in manifest_entries if entry["status"] == "FALSE_POSITIVE"
        ),
        "confirmed_or_resolved": sum(
            1
            for entry in manifest_entries
            if entry["status"] in {"RESOLVED", "ACKNOWLEDGED", "OPEN"}
        ),
        "entries": manifest_entries,
    }
    (bundle_dir / "review_manifest.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    zip_path = export_root / f"{export_id}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file_path in sorted(bundle_dir.rglob("*")):
            if file_path.is_file():
                archive.write(file_path, arcname=file_path.relative_to(bundle_dir))

    summary["zip_bytes"] = zip_path.stat().st_size if zip_path.is_file() else 0
    return summary


def list_active_learning_exports(export_root: Path) -> list[dict]:
    if not export_root.is_dir():
        return []
    exports: list[dict] = []
    for manifest_file in sorted(
        export_root.glob("al-*/review_manifest.json"), reverse=True
    ):
        try:
            data = json.loads(manifest_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        export_id = manifest_file.parent.name
        zip_path = export_root / f"{export_id}.zip"
        exports.append(
            {
                "export_id": export_id,
                "created_at": data.get("created_at"),
                "samples": int(data.get("samples", 0)),
                "false_positives": int(data.get("false_positives", 0)),
                "confirmed_or_resolved": int(data.get("confirmed_or_resolved", 0)),
                "zip_available": zip_path.is_file(),
                "zip_bytes": zip_path.stat().st_size if zip_path.is_file() else 0,
            }
        )
    return exports


def cleanup_empty_export(bundle_dir: Path) -> None:
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir, ignore_errors=True)
