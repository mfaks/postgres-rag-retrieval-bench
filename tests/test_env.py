import json
import shutil
import subprocess

import pytest

from bench import env
from bench.env import image_digests, write_env


def _stack_running() -> bool:
    if not shutil.which("docker"):
        return False
    out = subprocess.run(
        ["docker", "compose", "ps", "--status", "running", "-q"], capture_output=True, text=True
    )
    return out.returncode == 0 and bool(out.stdout.strip())


def test_image_digests_is_unavailable_without_repo_digest(monkeypatch):
    inspected = {"a:1": '["a@sha256:abc"]', "b:1": "[]"}
    monkeypatch.setattr(env, "_docker", lambda *args: inspected[args[-1]])
    assert image_digests({"a": "a:1", "b": "b:1"}) == {"a": "a@sha256:abc", "b": "unavailable"}


@pytest.mark.skipif(not _stack_running(), reason="integration: needs docker and the stack up")
def test_write_env_records_hardware_os_docker_and_digests(tmp_path):
    path = tmp_path / "env.json"
    write_env(path)
    recorded = json.loads(path.read_text())
    assert {"hardware", "os", "docker_version", "image_digests"} <= recorded.keys()
    assert recorded["hardware"]["cpu_count"] > 0
    assert set(recorded["image_digests"]) == {"pgvector", "mongo"}
