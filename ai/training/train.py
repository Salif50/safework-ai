"""Train or resume a local PPE detection model."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import yaml

from ai.training.runtime import configure, select_device


def write_metrics(experiment, result, config, device, smoke=False):
    metrics = {key: float(value) for key, value in result.results_dict.items()}
    (experiment / "metrics.json").write_text(
        json.dumps(metrics, indent=2, allow_nan=False)
    )
    (experiment / "experiment_report.md").write_text(
        "# YOLO26n\n\n"
        f"- Périphérique demandé à PyTorch `{device}`\n"
        f"- Données `{config['data']}`\n"
        f"- Mode `{'smoke' if smoke else 'entraînement'}`\n"
        "- Mesures de validation dans metrics.json.\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("ai/configs/training.yaml"))
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--device")
    args = parser.parse_args()
    configure()
    from ultralytics import YOLO, settings

    settings.update({"sync": False})
    config = yaml.safe_load(args.config.read_text())
    device = select_device(args.device or config.pop("device", "auto"))
    if args.device:
        config.pop("device", None)
    print(f"Device: {device}", flush=True)
    if args.resume:
        checkpoint = args.resume.resolve(strict=True)
        model = YOLO(str(checkpoint))
        result = model.train(resume=True, device=device)
        write_metrics(
            Path(model.trainer.save_dir),
            result,
            {"data": model.trainer.args.data},
            device,
        )
        return
    model_path = Path(config.pop("model")).resolve(strict=True)
    config["data"] = str(Path(config["data"]).resolve(strict=True))
    if args.smoke:
        config.update(epochs=1, imgsz=320, fraction=0.05, batch=4)
    name = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    project = Path("experiments").resolve()
    experiment = project / (f"smoke-{name}" if args.smoke else name)
    experiment.mkdir(parents=True)
    (experiment / "training_config.yaml").write_text(
        yaml.safe_dump({"model": str(model_path), "device": device, **config})
    )
    model = YOLO(str(model_path))
    result = model.train(
        project=str(project),
        name=experiment.name,
        exist_ok=True,
        device=device,
        **config,
    )
    write_metrics(experiment, result, config, device, args.smoke)


if __name__ == "__main__":
    main()
