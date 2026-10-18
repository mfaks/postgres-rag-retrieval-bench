import json
import subprocess


def _compose_config():
    out = subprocess.run(
        ["docker", "compose", "config", "--format", "json"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return json.loads(out)["services"]


def _limits(name):
    return _compose_config()[name]["deploy"]["resources"]["limits"]


def test_both_dbs_have_identical_limits():
    assert _limits("pgvector") == _limits("mongo")


def test_images_are_pinned():
    for name, svc in _compose_config().items():
        tag = svc["image"].rsplit(":", 1)[-1]
        assert ":" in svc["image"] and tag != "latest", name
