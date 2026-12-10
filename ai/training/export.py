"""Export a validated local PPE checkpoint to ONNX or Core ML."""

import argparse
from pathlib import Path

from ai.training.runtime import configure


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--format", choices=["onnx", "coreml"], default="onnx")
    parser.add_argument("--imgsz", type=int, default=640)
    args = parser.parse_args()
    configure()
    from ultralytics import YOLO, settings

    settings.update({"sync": False})
    weights = args.weights.resolve(strict=True)
    model = YOLO(str(weights))
    exported = model.export(format=args.format, imgsz=args.imgsz)
    print(f"Exported: {exported}")


if __name__ == "__main__":
    main()
