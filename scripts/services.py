"""Start or stop SafeWork AI's local development processes."""

import argparse
import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from time import sleep

PID_FILE = Path("storage/dev-processes.json")


def stop(processes):
    for pid, identity in processes:
        try:
            command = subprocess.check_output(
                ["ps", "-o", "command=", "-p", str(pid)], text=True
            )
            if identity in command:
                os.killpg(pid, signal.SIGTERM)
        except (ProcessLookupError, subprocess.CalledProcessError):
            pass


def run():
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    if PID_FILE.exists():
        raise SystemExit(
            "Un journal de lancement existe. Exécuter make stop avant de redémarrer."
        )
    subprocess.run(["docker", "compose", "up", "-d", "--wait", "postgres"], check=True)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    commands = [
        (
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8765",
                "--reload",
                "--reload-dir",
                "backend",
                "--reload-dir",
                "ai",
            ],
            "backend.app.main:app",
        ),
        (
            [
                "node",
                "frontend/node_modules/vite/bin/vite.js",
                "frontend",
                "--config",
                "frontend/vite.config.ts",
                "--host",
                "127.0.0.1",
            ],
            "frontend/node_modules/vite/bin/vite.js",
        ),
    ]
    processes = []
    try:
        for command, identity in commands:
            processes.append(
                (subprocess.Popen(command, start_new_session=True), identity)
            )
        PID_FILE.write_text(
            json.dumps([(process.pid, identity) for process, identity in processes])
        )
        while all(process.poll() is None for process, _ in processes):
            sleep(0.5)
        if any(process.returncode not in (None, 0) for process, _ in processes):
            raise SystemExit("Un service SafeWork AI s’est arrêté avec une erreur.")
    finally:
        stop([(process.pid, identity) for process, identity in processes])
        PID_FILE.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop"])
    args = parser.parse_args()
    if args.action == "start":
        try:
            run()
        except KeyboardInterrupt:
            pass
    elif PID_FILE.exists():
        stop(json.loads(PID_FILE.read_text()))
        PID_FILE.unlink(missing_ok=True)
    if args.action == "stop":
        subprocess.run(["docker", "compose", "stop", "postgres"], check=True)


if __name__ == "__main__":
    main()
