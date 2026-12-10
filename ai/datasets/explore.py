"""Generate exploratory dataset figures from the audit and actual annotations."""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw


def chart(title, data, output, subtitle):
    width, row = 1050, 33
    canvas = Image.new("RGB", (width, 120 + row * len(data)), "#ffffff")
    draw = ImageDraw.Draw(canvas)
    draw.text((25, 22), title, fill="#0f172a", font_size=24)
    draw.text((25, 57), subtitle, fill="#475569", font_size=15)
    maximum = max(data.values(), default=1)
    for index, (key, count) in enumerate(data.items()):
        y = 94 + row * index
        draw.text((25, y), str(key), fill="#192b39", font_size=15)
        length = round(720 * count / maximum)
        draw.rounded_rectangle(
            (170, y, 170 + max(length, 1), y + 17), radius=3, fill="#059669"
        )
        draw.text((181 + length, y), str(count), fill="#192b39", font_size=15)
    canvas.save(output)


def example(root, sample, output):
    path = root / sample
    annotation = (
        path.parent.parent.parent / "labels" / path.parent.name / (path.stem + ".txt")
    )
    import yaml

    classes = yaml.safe_load((root / "dataset.yaml").read_text())["names"]
    with Image.open(path) as source:
        image = source.convert("RGB")
    image.thumbnail((1250, 950))
    draw = ImageDraw.Draw(image)
    width, height = image.size
    colors = ["#046c4e", "#c2410c", "#4338ca", "#be123c", "#0e7490", "#475569"]
    for line in annotation.read_text().splitlines():
        label, x, y, w, h = line.split()
        x, y, w, h = map(float, (x, y, w, h))
        color = colors[int(label) % len(colors)]
        left, top = (x - w / 2) * width, (y - h / 2) * height
        draw.rectangle(
            (left, top, (x + w / 2) * width, (y + h / 2) * height),
            outline=color,
            width=3,
        )
        draw.text(
            (left + 2, max(0, top - 12)),
            classes[int(label)],
            fill="white",
            stroke_fill=color,
            stroke_width=2,
        )
    image.save(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data", type=Path, default=Path("resources/datasets/construction-ppe")
    )
    parser.add_argument(
        "--output", type=Path, default=Path("experiments/dataset-audit")
    )
    args = parser.parse_args()
    audit = json.loads((args.data / "audit.json").read_text())
    args.output.mkdir(parents=True, exist_ok=True)
    totals = {
        key: value + audit["classes"]["val"].get(key, 0)
        for key, value in audit["classes"]["train"].items()
    }
    chart(
        "Annotations par classe",
        dict(sorted(totals.items(), key=lambda pair: -pair[1])),
        args.output / "classes.png",
        "Archive Construction-PPE, partitions originales",
    )
    chart(
        "Dimensions des images",
        dict(sorted(audit["dimensions"].items())),
        args.output / "dimensions.png",
        "Largeur × hauteur en pixels",
    )
    chart(
        "Aire des boîtes",
        dict(sorted(audit["box_area_bins"].items())),
        args.output / "areas.png",
        "Fraction de l’image, bornes basses des intervalles",
    )
    for split in ("train", "val", "test"):
        sample = (args.data / f"{split}.txt").read_text().splitlines()[0]
        example(args.data, sample, args.output / f"example-{split}.jpg")


if __name__ == "__main__":
    main()
