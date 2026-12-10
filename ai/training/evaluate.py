"""Evaluate a trusted local checkpoint against the reserved dataset split."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from ai.training.runtime import configure, select_device


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument(
        "--data", default="resources/datasets/construction-ppe/dataset.yaml", type=Path
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--device", default="auto")
    args = parser.parse_args()
    configure()
    from ultralytics import YOLO, settings

    settings.update({"sync": False})
    weights = args.weights.resolve(strict=True)
    data = args.data.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    device = select_device(args.device)
    model = YOLO(str(weights))
    started = perf_counter()
    metrics = model.val(
        data=str(data),
        split="test",
        device=device,
        plots=True,
        project=str(output.parent),
        name=output.name,
        exist_ok=True,
        workers=0,
    )
    classes = {}
    for index, category in enumerate(metrics.box.ap_class_index):
        precision, recall, ap50, ap = map(float, metrics.box.class_result(index))
        classes[model.names[int(category)]] = {
            "precision": precision,
            "recall": recall,
            "f1": 2 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0,
            "mAP50": ap50,
            "mAP50-95": ap,
        }
    summary = {key: float(value) for key, value in metrics.results_dict.items()}
    precision, recall = summary["metrics/precision(B)"], summary["metrics/recall(B)"]
    aggregate_f1 = (
        2 * precision * recall / (precision + recall) if precision + recall else 0.0
    )
    import psutil

    report = {
        "device": device,
        "metrics": {**summary, "f1_from_aggregate_precision_recall": aggregate_f1},
        "speed_ms": metrics.speed,
        "elapsed_seconds": perf_counter() - started,
        "rss_end_bytes": psutil.Process().memory_info().rss,
        "classes": classes,
    }
    (output / "metrics.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    class_rows = [
        f"| {name} | {value['precision']:.3f} | {value['recall']:.3f} | {value['f1']:.3f} "
        f"| {value['mAP50']:.3f} | {value['mAP50-95']:.3f} |"
        for name, value in classes.items()
    ]
    speed = metrics.speed.get("inference")
    lines = [
        "# Évaluation Construction-PPE",
        "",
        f"Checkpoint `{weights.name}` de l’expérience `{weights.parents[1].name}`. Périphérique `{device}`.",
        "",
        f"- Précision {precision:.3f}, rappel {recall:.3f}, F1 dérivé {aggregate_f1:.3f}.",
        f"- mAP50 {summary['metrics/mAP50(B)']:.3f}, mAP50–95 {summary['metrics/mAP50-95(B)']:.3f}.",
        f"- Inférence `{speed:.2f} ms/image` sur la partition de test."
        if speed is not None
        else "- Latence indisponible.",
        f"- Durée du test {report['elapsed_seconds']:.1f} s. Mémoire résidente finale {report['rss_end_bytes'] / 1024**2:.0f} Mio.",
        "",
        "| Classe | Précision | Rappel | F1 | mAP50 | mAP50–95 |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        *class_rows,
        "",
        "Le test interne utilise des images réservées de Construction-PPE. Le taux de fausses alertes et le taux de violations manquées nécessitent des annotations d’incidents sur des séquences de terrain. L’IoU moyen par détection appariée n’a pas été calculé.",
    ]
    (output / "report.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
