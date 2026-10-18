import json
import subprocess

import pytest

BASE = ["docker-compose.yml"]
CI = [*BASE, "docker-compose.ci.yml"]


def _compose_config(files):
    out = subprocess.run(
        ["docker", "compose", *[a for f in files for a in ("-f", f)], "config", "--format", "json"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return json.loads(out)["services"]


def _limits(files, name):
    return _compose_config(files)[name]["deploy"]["resources"]["limits"]


@pytest.mark.parametrize("files", [BASE, CI], ids=["base", "ci"])
def test_both_dbs_have_identical_limits(files):
    assert _limits(files, "pgvector") == _limits(files, "mongo")


def test_base_is_4_cpu_8g_and_ci_is_2_cpu_4g():
    for name in ("pgvector", "mongo"):
        assert _limits(BASE, name)["cpus"] == 4
        assert int(_limits(BASE, name)["memory"]) == 8 * 1024**3
        assert _limits(CI, name)["cpus"] == 2
        assert int(_limits(CI, name)["memory"]) == 4 * 1024**3


@pytest.mark.parametrize("files", [BASE, CI], ids=["base", "ci"])
def test_images_are_pinned(files):
    for name, svc in _compose_config(files).items():
        tag = svc["image"].rsplit(":", 1)[-1]
        assert ":" in svc["image"] and tag != "latest", name
