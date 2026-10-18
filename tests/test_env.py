import json

from bench.env import write_env


def test_write_env_records_hardware_os_docker_and_digests(tmp_path):
    path = tmp_path / "env.json"
    write_env(path)
    env = json.loads(path.read_text())
    assert {"hardware", "os", "docker_version", "image_digests"} <= env.keys()
    assert env["hardware"]["cpu_count"] > 0
    assert set(env["image_digests"]) == {"pgvector", "mongod", "mongot"}
