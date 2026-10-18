import json
import subprocess

import pytest

BASE = ["docker-compose.yml"]
CI = [*BASE, "docker-compose.ci.yml"]


def _compose_config(files=BASE):
    out = subprocess.run(
        ["docker", "compose", *[a for f in files for a in ("-f", f)], "config", "--format", "json"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return json.loads(out)["services"]


@pytest.mark.parametrize("files", [BASE, CI], ids=["base", "ci"])
def test_both_sides_get_equal_total_limits(files):
    services = _compose_config(files)

    def total(names):
        limits = [services[n]["deploy"]["resources"]["limits"] for n in names]
        return (
            sum(float(x["cpus"]) for x in limits),
            sum(int(x["memory"]) for x in limits),
        )

    assert total(["pgvector"]) == total(["mongod", "mongot"])


def test_images_are_pinned():
    for name, svc in _compose_config().items():
        tag = svc["image"].rsplit(":", 1)[-1]
        assert ":" in svc["image"] and tag != "latest", name


def test_base_limits_and_ci_override_is_smaller():
    base, ci = _compose_config(BASE), _compose_config(CI)
    assert base["pgvector"]["deploy"]["resources"]["limits"]["cpus"] == 4
    assert ci["pgvector"]["deploy"]["resources"]["limits"]["cpus"] == 2
