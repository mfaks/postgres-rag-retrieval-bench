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


def test_both_sides_get_equal_total_limits():
    services = _compose_config()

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
