"""Preview or apply the local media retention policy."""

import argparse
import os
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select

from backend.app.database import Analysis, now, transaction
from backend.app.worker import STORAGE

MEDIA = {
    "original.jpg",
    "original.jpeg",
    "original.png",
    "original.webp",
    "original.mp4",
    "original.mov",
    "original.avi",
    "original.mkv",
    "result.jpg",
    "result.mp4",
    "snapshot.jpg",
}


def expire_media(root: Path, days: int, *, apply: bool) -> tuple[int, int]:
    cutoff = now() - timedelta(days=days)
    with transaction() as db:
        ids = db.scalars(
            select(Analysis.id).where(
                Analysis.created_at < cutoff, Analysis.status != "RUNNING"
            )
        ).all()
    total = size = 0
    for identifier in ids:
        folder = root / str(identifier)
        if folder.is_symlink() or not folder.is_dir():
            continue
        for name in MEDIA:
            path = folder / name
            if path.is_symlink() or not path.is_file():
                continue
            try:
                file_size = path.stat().st_size
                if apply:
                    path.unlink()
            except FileNotFoundError:
                continue
            size += file_size
            total += 1
    return total, size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--days", type=int, default=int(os.getenv("SAFEWORK_RETENTION_DAYS", "30"))
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.days < 1:
        parser.error("--days must be at least 1")
    count, size = expire_media(STORAGE, args.days, apply=args.apply)
    mode = "removed" if args.apply else "eligible (dry run)"
    print(f"{count} files {mode}, {size} bytes")


if __name__ == "__main__":
    main()
