"""Measure warmed PPE inference on a local image."""

import argparse
import json
from pathlib import Path
from statistics import median

from ai.inference.detector import Detector


def main():
    import cv2

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("image", type=Path)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--runs", type=int, default=30)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    frame = cv2.imread(str(args.image))
    if frame is None:
        parser.error("image cannot be decoded")
    model = Detector(args.weights, args.device)
    for _ in range(3):
        model.predict(frame)
    latencies = sorted(model.predict(frame).latency_ms for _ in range(args.runs))
    print(
        json.dumps(
            {
                "device": model.device,
                "iterations": args.runs,
                "median_ms": median(latencies),
                "p95_ms": latencies[(95 * len(latencies) - 1) // 100],
                "mean_fps": len(latencies) * 1000 / sum(latencies),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
