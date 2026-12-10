"""Exercise real local inference. The derived video is a synthetic transport fixture."""

import argparse
import json
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests
from websockets.sync.client import connect


def upload(base, kind, path):
    with path.open("rb") as source:
        response = requests.post(
            f"{base}/analysis/{kind}", files={"file": (path.name, source)}, timeout=15
        )
    response.raise_for_status()
    return response.json()["id"]


def result(base, identifier, seconds=120):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            response = requests.get(f"{base}/sessions/{identifier}", timeout=15)
        except requests.Timeout:
            continue
        response.raise_for_status()
        data = response.json()
        if data["status"] != "RUNNING":
            return data
        time.sleep(0.2)
    raise TimeoutError(identifier)


def require_complete(data):
    if data["status"] != "COMPLETED":
        raise RuntimeError(
            f"Analysis ended with {data['status']}: {data['result'].get('error')}"
        )


def export(base, kind, identifier, output):
    response = requests.get(f"{base}/analysis/{kind}/{identifier}/result", timeout=15)
    response.raise_for_status()
    output.write_bytes(response.content)


def verify_live(base, camera):
    source = requests.post(f"{base}/live/sessions", json={"camera": camera}, timeout=5)
    source.raise_for_status()
    identifier = source.json()["id"]
    origin = urlsplit(base)
    scheme = "wss" if origin.scheme == "https" else "ws"
    websocket_url = f"{scheme}://{origin.netloc}{origin.path}/ws/{identifier}"
    try:
        with connect(
            websocket_url, origin=f"{origin.scheme}://{origin.netloc}", open_timeout=10
        ) as ws:
            data = json.loads(ws.recv(timeout=20))
            if data["type"] == "SESSION_STARTED":
                data = json.loads(ws.recv(timeout=20))
            assert data["type"] == "DETECTION_RESULT", data
        with requests.get(
            f"{base}/live/sessions/{identifier}/stream", stream=True, timeout=6
        ) as stream:
            stream.raise_for_status()
            chunk = next(stream.iter_content(chunk_size=256))
            assert b"Content-Type: image/jpeg" in chunk
    finally:
        requests.post(f"{base}/live/sessions/{identifier}/stop", timeout=5)
    assert result(base, identifier)["status"] == "STOPPED"
    print("Physical camera, MJPEG stream, WebSocket and stop passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:18765/api/v1")
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--camera-index", type=int)
    parser.add_argument("--artifacts", type=Path, required=True)
    args = parser.parse_args()
    args.artifacts.mkdir(parents=True, exist_ok=False)
    image_id = upload(args.base, "images", args.image)
    image_result = result(args.base, image_id)
    require_complete(image_result)
    export(args.base, "images", image_id, args.artifacts / "annotated.jpg")
    for extension in ("json", "csv", "pdf"):
        reply = requests.get(
            f"{args.base}/reports/sessions/{image_id}",
            params={"format": extension},
            timeout=15,
        )
        reply.raise_for_status()
        (args.artifacts / f"report.{extension}").write_bytes(reply.content)
    video = args.artifacts / "derived-fixture.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-loop",
            "1",
            "-framerate",
            "8",
            "-i",
            str(args.image),
            "-t",
            "2",
            "-vf",
            "scale=640:-2",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(video),
        ],
        check=True,
    )
    bad_image = requests.post(
        f"{args.base}/analysis/images",
        files={"file": ("corrupt.jpg", b"not a JPEG")},
        timeout=5,
    )
    assert bad_image.status_code == 415
    corrupt = args.artifacts / "corrupt.mp4"
    corrupt.write_bytes(b"not an MP4")
    corrupt_result = result(args.base, upload(args.base, "videos", corrupt))
    assert corrupt_result["status"] == "FAILED"
    video_id = upload(args.base, "videos", video)
    video_result = result(args.base, video_id)
    require_complete(video_result)
    assert video_result["result"]["frames"] == 16
    export(args.base, "videos", video_id, args.artifacts / "annotated.mp4")
    subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_name",
            "-of",
            "csv=p=0",
            str(args.artifacts / "annotated.mp4"),
        ],
        check=True,
    )
    cancel_id = upload(args.base, "videos", video)
    response = requests.post(
        f"{args.base}/analysis/videos/{cancel_id}/cancel", timeout=5
    )
    response.raise_for_status()
    assert result(args.base, cancel_id)["status"] == "CANCELLED"
    print(
        f"Image {image_id}, derived video {video_id}, 16 frames, invalid media and cancellation passed, JSON/CSV/PDF exports passed"
    )

    if args.camera_index is not None:
        verify_live(args.base, args.camera_index)


if __name__ == "__main__":
    main()
