"""Record the environment a run executed in, to `results/env.json`."""

import json
import os
import platform
import subprocess
from pathlib import Path

import psutil


def _docker(*args: str) -> str:
    return subprocess.run(
        ["docker", *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def write_env(path: Path = Path("results/env.json")) -> dict:
    services = json.loads(_docker("compose", "config", "--format", "json"))["services"]
    env = {
        "hardware": {
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
            "memory_bytes": psutil.virtual_memory().total,
        },
        "os": platform.platform(),
        "docker_version": _docker("version", "--format", "{{.Server.Version}}"),
        "image_digests": {
            name: _docker("image", "inspect", "--format", "{{index .RepoDigests 0}}", svc["image"])
            for name, svc in services.items()
            if name != "mongo-init"
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(env, indent=2))
    return env


if __name__ == "__main__":
    write_env()
