"""Build the base, held-out and query sets and the ground truth (ADR 0002), into `data/`."""

import hashlib
import json
import urllib.request
from pathlib import Path

import numpy as np
import pyarrow.compute as pc
import pyarrow.parquet as pq
import yaml

DATA_DIR = Path("data")
HF = "https://huggingface.co"


def download(dataset: str, revision: str, raw_dir: Path) -> list[Path]:
    """Fetch every parquet shard at a pinned revision, skipping shards already on disk."""
    with urllib.request.urlopen(f"{HF}/api/datasets/{dataset}/tree/{revision}/data") as r:
        listing = [e for e in json.load(r) if e["path"].endswith(".parquet")]
    raw_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for entry in sorted(listing, key=lambda e: e["path"]):
        path = raw_dir / Path(entry["path"]).name
        if not path.exists() or path.stat().st_size != entry["size"]:
            part = path.with_suffix(".part")
            url = f"{HF}/datasets/{dataset}/resolve/{revision}/{entry['path']}"
            urllib.request.urlretrieve(url, part)
            part.rename(path)
        paths.append(path)
    return paths


def load_shards(paths) -> tuple[np.ndarray, np.ndarray]:
    """Read `_id` and the `openai` embedding column from every shard, in order (ADR step 1)."""
    ids, vectors = [], []
    for path in paths:
        table = pq.read_table(path, columns=["_id", "openai"])
        col = table.column("openai").combine_chunks()
        lengths = pc.unique(pc.list_value_length(col)).to_pylist()
        if len(lengths) != 1:
            raise ValueError(f"{path}: vectors have mixed lengths {lengths}")
        vectors.append(col.flatten().to_numpy().astype(np.float32).reshape(len(col), lengths[0]))
        ids.append(table.column("_id").to_numpy())
    return np.concatenate(ids), np.concatenate(vectors)


def recall_at_k(returned, truth, k: int = 10) -> float:
    """|first k returned ∩ truth| / |truth|; -1 in truth is padding for sessions smaller than k."""
    truth = {int(t) for t in truth if t >= 0}
    if not truth:
        raise ValueError("ground truth is empty")
    return len(truth & {int(r) for r in returned[:k]}) / len(truth)


def ground_truth(base, base_sessions, query, n_sessions: int, k: int = 10) -> np.ndarray:
    """Exact top-k base ids by inner product, ties to the lower id, per (session, query);
    -1 pads sessions under k."""
    gt = np.full((n_sessions, len(query), k), -1, dtype=np.int32)
    order = np.argsort(base_sessions, kind="stable")
    bounds = np.searchsorted(base_sessions[order], np.arange(n_sessions + 1))
    for s in range(n_sessions):
        ids = order[bounds[s] : bounds[s + 1]]
        if len(ids) == 0:
            continue
        scores = query @ base[ids].T  # (query, session size)
        n_top = min(k, len(ids))
        # ids ascend within a session, so a stable sort orders by (-score, id)
        top = np.argsort(-scores, axis=1, kind="stable")[:, :n_top]
        gt[s, :, :n_top] = ids[top]
    return gt


def zipf_sizes(n_items: int, n_sessions: int, s: float) -> np.ndarray:
    """Session sizes proportional to 1/rank^s, by largest remainder so they sum to n_items."""
    raw = 1 / np.arange(1, n_sessions + 1) ** s
    raw *= n_items / raw.sum()
    sizes = np.floor(raw).astype(np.int64)
    sizes[np.argsort(sizes - raw, kind="stable")[: n_items - sizes.sum()]] += 1
    return sizes


def prepare(ids, vectors, cfg: dict) -> tuple[dict, dict]:
    """ADR 0002 steps 2-8 on the full set: returns the arrays and the manifest."""
    if vectors.shape != (cfg["expected_rows"], cfg["dim"]):
        raise ValueError(f"expected {(cfg['expected_rows'], cfg['dim'])}, got {vectors.shape}")
    norms = np.linalg.norm(vectors, axis=1)
    manifest = {
        "seed": cfg["seed"],
        "rows": len(vectors),
        "dim": cfg["dim"],
        "norm_stats": {
            stat: float(getattr(norms, stat)()) for stat in ("min", "max", "mean", "std")
        },
        "duplicate_ids": len(ids) - len(np.unique(ids)),
    }
    rng = np.random.default_rng(cfg["seed"])
    n_base, n_held, n_query = cfg["base"], cfg["held_out"], cfg["query"]
    total = n_base + n_held + n_query
    sample_size = min(len(vectors), round(total * (1 + cfg["oversample"])))
    sample = vectors[np.sort(rng.choice(len(vectors), sample_size, replace=False))]
    _, first = np.unique(sample, axis=0, return_index=True)
    sample = sample[np.sort(first)]
    manifest |= {"sample_size": sample_size, "dropped_duplicates": sample_size - len(sample)}
    if len(sample) < total:
        raise ValueError(f"{len(sample)} unique vectors left, need {total}")
    sample = sample[np.sort(rng.choice(len(sample), total, replace=False))]
    sample /= np.linalg.norm(sample, axis=1, keepdims=True)
    sample = sample[rng.permutation(total)]
    sets = {
        "base": sample[:n_base],
        "held_out": sample[n_base : n_base + n_held],
        "query": sample[n_base + n_held :],
    }
    n_sessions = cfg["sessions"]
    sizes = {}
    for name in ("base", "held_out"):
        sizes[name] = zipf_sizes(len(sets[name]), n_sessions, cfg["zipf_s"])
        labels = np.repeat(np.arange(n_sessions, dtype=np.int32), sizes[name])
        sets[f"{name}_sessions"] = rng.permutation(labels)
    by_size = np.argsort(-sizes["base"], kind="stable")

    def describe(sid):
        return {
            "id": int(sid),
            "base_size": int(sizes["base"][sid]),
            "held_out_size": int(sizes["held_out"][sid]),
        }

    manifest["sessions"] = {
        "count": n_sessions,
        "zipf_s": cfg["zipf_s"],
        "heavy": describe(by_size[0]),
        "light": describe(by_size[n_sessions // 2]),
    }
    return sets, manifest


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main() -> None:
    cfg = yaml.safe_load(Path("config/experiments.yaml").read_text())["data"]
    paths = download(cfg["dataset"], cfg["revision"], DATA_DIR / "raw")
    ids, vectors = load_shards(paths)
    sets, manifest = prepare(ids, vectors, cfg)
    del ids, vectors
    sets["ground_truth"] = ground_truth(
        sets["base"], sets["base_sessions"], sets["query"], cfg["sessions"], cfg["k"]
    )
    for name, array in sets.items():
        np.save(DATA_DIR / f"{name}.npy", array)
    manifest |= {
        "shards": {p.name: sha256(p) for p in paths},
        "dataset": cfg["dataset"],
        "revision": cfg["revision"],
        "model": cfg["model"],
        "k": cfg["k"],
        "ids": "base ids are row indexes of base.npy; held-out ids are len(base) + row index",
        "ground_truth": "ground_truth.npy[session, query] = top-k base ids, -1 padded",
    }
    (DATA_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
