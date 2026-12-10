"""Local Ultralytics configuration and hardware selection."""

import os
from pathlib import Path


def configure() -> None:
    os.environ.setdefault("YOLO_OFFLINE", "true")
    os.environ.setdefault("YOLO_AUTOINSTALL", "false")
    os.environ.setdefault("YOLO_CONFIG_DIR", str(Path("storage/ultralytics").resolve()))
    os.environ.setdefault("MPLCONFIGDIR", str(Path("storage/matplotlib").resolve()))


def select_device(requested: str = "auto") -> str:
    import torch

    if requested != "auto":
        return requested
    if torch.backends.mps.is_available():
        try:
            torch.ones(1, device="mps").cpu()
            return "mps"
        except RuntimeError:
            pass
    return "0" if torch.cuda.is_available() else "cpu"
