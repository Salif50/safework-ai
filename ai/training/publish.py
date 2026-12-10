"""Publish a trusted local checkpoint only after its reserved-test evaluation."""

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile

DIRECTORY = Path("storage/models")
WEIGHTS_NAME = "best.pt"
MANIFEST_NAME = "evaluated.json"


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def publish(experiment: Path) -> dict:
    experiment = experiment.resolve(strict=True)
    if experiment.parent != Path("experiments").resolve() or experiment.name.startswith(
        "smoke-"
    ):
        raise ValueError("Choose a completed local training experiment")
    training = json.loads((experiment / "metrics.json").read_text())
    evaluation = json.loads(
        (experiment / "test-evaluation" / "metrics.json").read_text()
    )
    if not training or not evaluation.get("metrics"):
        raise ValueError("Training and test metrics are required")
    source = experiment / "weights" / WEIGHTS_NAME
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DIRECTORY) as folder:
        temp = Path(folder) / WEIGHTS_NAME
        shutil.copyfile(source, temp)
        with ZipFile(temp) as archive:
            if member := archive.testzip():
                raise ValueError(f"Invalid checkpoint component: {member}")
        manifest = {
            "experiment": experiment.name,
            "sha256": checksum(temp),
            "metrics": evaluation["metrics"],
        }
        metadata = temp.with_name(MANIFEST_NAME)
        metadata.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
        temp.replace(DIRECTORY / WEIGHTS_NAME)
        metadata.replace(DIRECTORY / MANIFEST_NAME)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", type=Path)
    args = parser.parse_args()
    print(json.dumps(publish(args.experiment), indent=2))


if __name__ == "__main__":
    main()
