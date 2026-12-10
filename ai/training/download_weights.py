"""Download and verify the official YOLO26n initialization checkpoint."""

import argparse
import hashlib
import tempfile
import urllib.request
from pathlib import Path

URL = "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.pt"
SHA256 = "9b09cc8bf347f0fc8a5f7657480587f25db09b34bf33b0652110fb03a8ad4fef"


def verified(path: Path) -> bool:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == SHA256


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output
    if output.exists():
        if not verified(output):
            raise ValueError(f"Existing checkpoint failed verification: {output}")
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        temp = Path(directory) / output.name
        urllib.request.urlretrieve(URL, temp)
        if not verified(temp):
            raise ValueError("Downloaded checkpoint failed SHA-256 verification")
        temp.replace(output)


if __name__ == "__main__":
    main()
