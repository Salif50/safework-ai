"""Validate and prepare the supplied Construction-PPE archive."""

import argparse
import hashlib
import json
import math
import random
import re
import shutil
import tempfile
from collections import Counter, defaultdict
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import yaml
from PIL import Image

MEMBER = re.compile(
    r"construction-ppe/(images|labels)/(train|val)/([a-zA-Z0-9_-]+)\.(jpg|txt)"
)
METADATA = {"README.md", "LICENSE.txt", "data.yaml", "manifest.jsonl"}
ROOT = Path("construction-ppe")


def validate_box(line, classes):
    category, x, y, width, height = line.split()
    category = int(category)
    x, y, width, height = map(float, (x, y, width, height))
    if category not in classes or not all(map(math.isfinite, (x, y, width, height))):
        raise ValueError("Invalid class or coordinates")
    left, top, right, bottom = (
        x - width / 2,
        y - height / 2,
        x + width / 2,
        y + height / 2,
    )
    if (
        min(width, height) <= 0
        or min(left, top) < -1e-5
        or max(right, bottom) > 1 + 1e-5
    ):
        raise ValueError("Box outside the allowed coordinate range")
    bounds = tuple(min(1, max(0, value)) for value in (left, top, right, bottom))
    left, top, right, bottom = bounds
    clipped = bounds != (x - width / 2, y - height / 2, x + width / 2, y + height / 2)
    if not clipped:
        return category, width * height, line, False
    return (
        category,
        (right - left) * (bottom - top),
        (
            f"{category} {(left + right) / 2:.9f} {(top + bottom) / 2:.9f} "
            f"{right - left:.9f} {bottom - top:.9f}"
        ),
        True,
    )


def signed_fingerprint(image):
    pixels = list(
        image.convert("L").resize((9, 8), Image.Resampling.LANCZOS).get_flattened_data()
    )
    return sum(
        (pixels[row * 9 + column] > pixels[row * 9 + column + 1]) << (row * 8 + column)
        for row in range(8)
        for column in range(8)
    )


def inspect(zip_path, output):
    counts = defaultdict(Counter)
    dimensions = Counter()
    areas = Counter()
    hashes = set()
    images = {}
    clipped = 0
    empty = 0
    with ZipFile(zip_path) as archive:
        members = archive.infolist()
        names = {member.filename for member in members}
        if (
            len(names) != len(members)
            or sum(member.file_size for member in members) > 2_000_000_000
        ):
            raise ValueError("Duplicate archive members or unexpected expanded size")
        image_names = []
        label_names = set()
        for member in members:
            name = member.filename
            match = MEMBER.fullmatch(name)
            if (
                name in {f"{ROOT}/{item}" for item in METADATA}
                and member.file_size <= 2_000_000
            ):
                continue
            if not match or member.file_size > 25_000_000:
                raise ValueError(f"Unexpected archive member: {name}")
            kind, _, _, extension = match.groups()
            if (kind, extension) == ("images", "jpg"):
                image_names.append(name)
            elif (kind, extension) == ("labels", "txt"):
                label_names.add(name)
            else:
                raise ValueError(f"Unexpected file type: {name}")
        classes = yaml.safe_load(archive.read(f"{ROOT}/data.yaml"))["names"]
        if set(classes) != set(range(len(classes))) or len(
            set(classes.values())
        ) != len(classes):
            raise ValueError("Inconsistent class mapping")
        rows = [
            json.loads(line)
            for line in archive.read(f"{ROOT}/manifest.jsonl").splitlines()
        ]
        manifest = {(row["split"], row["file"]): row for row in rows}
        if len(manifest) != len(rows) or len(manifest) != len(image_names):
            raise ValueError("Manifest coverage differs from archive")
        for name in sorted(image_names):
            path = Path(name)
            split = path.parent.name
            label = str(ROOT / "labels" / split / f"{path.stem}.txt")
            label_names.remove(label)
            row = manifest[split, path.name]
            raw = archive.read(name)
            sha = hashlib.sha256(raw).hexdigest()
            if sha != row["sha256"] or sha in hashes:
                raise ValueError(f"Checksum mismatch or exact duplicate: {name}")
            hashes.add(sha)
            with Image.open(BytesIO(raw)) as image:
                if image.format != "JPEG" or image.width * image.height > 40_000_000:
                    raise ValueError(f"Unexpected image format or dimensions: {name}")
                image.load()
                dimensions[f"{image.width}x{image.height}"] += 1
                fingerprints = tuple(
                    signed_fingerprint(variant)
                    for variant in (
                        image,
                        image.transpose(Image.Transpose.FLIP_LEFT_RIGHT),
                    )
                )
            images[name] = (split, fingerprints)
            lines = archive.read(label).decode().splitlines()
            if len(lines) != row["annotations"]:
                raise ValueError(f"Annotation count differs from manifest: {label}")
            empty += not lines
            normalized = []
            for index, line in enumerate(lines, 1):
                try:
                    category, area, corrected, was_clipped = validate_box(line, classes)
                except ValueError as error:
                    raise ValueError(f"{label}:{index}: {error}") from error
                counts[split][classes[category]] += 1
                areas[f"{min(9, int(area * 10)) / 10:.1f}"] += 1
                clipped += was_clipped
                normalized.append(corrected)
            if output:
                for target in (output / name, output / label):
                    target.parent.mkdir(parents=True, exist_ok=True)
                (output / name).write_bytes(raw)
                (output / label).write_text("".join(f"{line}\n" for line in normalized))

        if label_names:
            raise ValueError(f"Orphan labels: {len(label_names)}")
        if output:
            for name in METADATA:
                (output / ROOT / name).write_bytes(archive.read(f"{ROOT}/{name}"))
    return (
        classes,
        images,
        {
            "images": Counter(split for split, _ in images.values()),
            "classes": counts,
            "dimensions": dimensions,
            "box_area_bins": areas,
            "empty_annotations": empty,
            "clipped_boxes": clipped,
        },
    )


def split_images(images):
    """Group candidate near-duplicates and preserve the official validation partition."""
    parents = {name: name for name in images}

    def root(name):
        while parents[name] != name:
            parents[name] = parents[parents[name]]
            name = parents[name]
        return name

    entries = list(images.items())
    for i, (name, (_, (fingerprint, _))) in enumerate(entries):
        for other_index in range(i):
            other, (_, other_fingerprints) = entries[other_index]
            if (
                min((fingerprint ^ value).bit_count() for value in other_fingerprints)
                <= 5
            ):
                parents[root(name)] = root(other)
    groups = defaultdict(list)
    for name in images:
        groups[root(name)].append(name)
    splits = {"train": [], "val": [], "test": []}
    eligible = []
    excluded = []
    for group in groups.values():
        if any(images[name][0] == "val" for name in group):
            splits["val"].extend(name for name in group if images[name][0] == "val")
            excluded.extend(name for name in group if images[name][0] == "train")
        else:
            eligible.append(group)
    random.Random(42).shuffle(eligible)
    target = max(1, round(sum(map(len, eligible)) * 0.15))
    for group in eligible:
        split = "test" if len(splits["test"]) < target else "train"
        splits[split].extend(group)
    if not all(splits.values()):
        raise ValueError("Preparation produced an empty split")
    return splits, excluded, sum(len(group) > 1 for group in groups.values())


def prepare(zip_path, target):
    if target and target.exists():
        raise FileExistsError(f"Prepared dataset already exists: {target}")
    if target:
        target.parent.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory(dir=target.parent)
        if target
        else nullcontext() as directory
    ):
        output = Path(directory) if directory else None
        classes, images, report = inspect(zip_path, output)
        splits, excluded, groups = split_images(images)
        report.update(
            {
                "prepared_splits": {key: len(names) for key, names in splits.items()},
                "near_duplicate_groups": groups,
                "excluded_train_candidates": excluded,
            }
        )
        if target:
            final = target.resolve()
            config = {"path": str(final), "names": classes}
            for key, names in splits.items():
                index = f"{key}.txt"
                config[key] = index
                (output / index).write_text(
                    "".join(f"./{name}\n" for name in sorted(names))
                )
            (output / "dataset.yaml").write_text(
                yaml.safe_dump(config, sort_keys=False)
            )
            (output / "audit.json").write_text(json.dumps(report, indent=2) + "\n")
            shutil.move(str(output), str(target))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive", type=Path, default=Path("datasets/construction-ppe.zip")
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.archive, args.output), indent=2))


if __name__ == "__main__":
    main()
