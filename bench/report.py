"""Generate Markdown tables, cookbook step-gain comparisons, costs, and error analysis."""

import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

from bench.data import DEFAULT_DATA_DIR, EVAL_FILE, load_queries
from bench.metrics import bootstrap_ci, pass_at_k
from bench.openrouter import CONTEXT_MODEL, MAIN_EMBED_MODEL, RERANK_MODEL, SWEEP_EMBED_MODEL

# Published Pass@k percentages from anthropics/claude-cookbooks at commit 8ad5de64
# (capabilities/contextual-embeddings/guide.ipynb, cells 14, 23, 28, 31).
COOKBOOK_PASS_AT_K: dict[str, tuple[float, float, float]] = {
    "vector": (80.92, 87.15, 90.06),
    "contextual_vector": (88.12, 92.34, 94.29),
    "contextual_hybrid": (88.86, 92.31, 95.23),
    "contextual_hybrid_rerank": (92.15, 95.26, 97.45),
}

TECHNIQUE_ORDER = (
    "vector",
    "contextual_vector",
    "hybrid",
    "contextual_hybrid",
    "hybrid_rerank",
    "contextual_hybrid_rerank",
)


def _latest_run_dir(results_dir: Path) -> Path:
    runs = sorted(
        p
        for p in results_dir.iterdir()
        if p.is_dir() and not p.name.startswith("smoke_") and (p / "per_query.csv").exists()
    )
    if not runs:
        raise FileNotFoundError(f"no benchmark runs found in {results_dir}")
    return runs[-1]


def _sum_cache_cost(path: Path) -> tuple[float, int]:
    if not path.exists():
        return 0.0, 0
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    cost = sum(float(row.get("usage", {}).get("cost", 0.0)) for row in lines)
    return cost, len(lines)


def _fmt_ci(scores: list[float]) -> str:
    mean = pass_at_k(scores) * 100.0
    low, high = bootstrap_ci(scores)
    return f"{mean:.2f}% [{low * 100.0:.1f}, {high * 100.0:.1f}]"


def _fmt_delta(delta: float) -> str:
    return f"{delta:+.2f}"


def generate_report(run_dir: Path, cache_dir: Path = Path("cache")) -> str:
    """Build a complete Markdown report for `run_dir`."""
    rows = list(csv.DictReader((run_dir / "per_query.csv").open(encoding="utf-8")))
    by_mt: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        by_mt[(row["embed_model"], row["technique"])].append(row)

    means: dict[tuple[str, str], tuple[float, float, float]] = {}
    out: list[str] = [f"# Benchmark report (`{run_dir.name}`)", ""]

    # 1. Main results table
    out.append("## Pass@k, 95% bootstrap CIs, and latency")
    out.append("")
    out.append("| Model | Technique | Pass@5 | Pass@10 | Pass@20 | SQL p50 | Rerank p50 |")
    out.append("|---|---|---:|---:|---:|---:|---:|")
    for model in (MAIN_EMBED_MODEL, SWEEP_EMBED_MODEL):
        for tech in TECHNIQUE_ORDER:
            rs = by_mt.get((model, tech))
            if not rs:
                continue
            p5 = [float(r["pass_at_5"]) for r in rs]
            p10 = [float(r["pass_at_10"]) for r in rs]
            p20 = [float(r["pass_at_20"]) for r in rs]
            means[(model, tech)] = (
                pass_at_k(p5) * 100.0,
                pass_at_k(p10) * 100.0,
                pass_at_k(p20) * 100.0,
            )
            sql_p50 = statistics.median(float(r["sql_ms"]) for r in rs)
            rr_vals = [float(r["rerank_ms"]) for r in rs if r["rerank_ms"]]
            rr_str = f"{statistics.median(rr_vals):.0f} ms" if rr_vals else "—"
            out.append(
                f"| `{model}` | `{tech}` | {_fmt_ci(p5)} | {_fmt_ci(p10)} | {_fmt_ci(p20)} "
                f"| {sql_p50:.2f} ms | {rr_str} |"
            )

    # 2. Step-gain comparison vs cookbook
    out.extend(["", "## Step gains vs. Claude cookbook (percentage points)", ""])
    out.append("| Step | Ours (`voyage-4`) Δ5 / Δ10 / Δ20 | Cookbook (`voyage-2`) Δ5 / Δ10 / Δ20 |")
    out.append("|---|---:|---:|")
    steps = (
        ("Vector → Contextual vector", "vector", "contextual_vector"),
        ("Contextual vector → Contextual hybrid", "contextual_vector", "contextual_hybrid"),
        (
            "Contextual hybrid → + Rerank",
            "contextual_hybrid",
            "contextual_hybrid_rerank",
        ),
        ("Full ladder (Vector → Contextual hybrid + rerank)", "vector", "contextual_hybrid_rerank"),
    )
    for label, prev_t, curr_t in steps:
        o_prev, o_curr = means[(MAIN_EMBED_MODEL, prev_t)], means[(MAIN_EMBED_MODEL, curr_t)]
        c_prev, c_curr = COOKBOOK_PASS_AT_K[prev_t], COOKBOOK_PASS_AT_K[curr_t]
        o_str = " / ".join(_fmt_delta(b - a) for a, b in zip(o_prev, o_curr, strict=True))
        c_str = " / ".join(_fmt_delta(b - a) for a, b in zip(c_prev, c_curr, strict=True))
        out.append(f"| {label} | {o_str} | {c_str} |")

    # 3. Measured OpenRouter costs
    out.extend(["", "## Measured API cost (from OpenRouter usage logs)", ""])
    out.append("| Component | Model | Records | Total cost | Unit cost |")
    out.append("|---|---|---:|---:|---:|")
    cost_specs = (
        (
            "Chunk contexts (one-off)",
            CONTEXT_MODEL,
            cache_dir / "llm" / f"{CONTEXT_MODEL.replace('/', '__')}.jsonl",
            "chunk",
        ),
        (
            "Embeddings (one-off)",
            MAIN_EMBED_MODEL,
            cache_dir / "embeddings" / f"{MAIN_EMBED_MODEL.replace('/', '__')}.jsonl",
            "text",
        ),
        (
            "Embeddings sweep (one-off)",
            SWEEP_EMBED_MODEL,
            cache_dir / "embeddings" / f"{SWEEP_EMBED_MODEL.replace('/', '__')}.jsonl",
            "text",
        ),
        (
            "Rerank: hybrid_rerank (per query)",
            RERANK_MODEL,
            cache_dir / "rerank" / f"{RERANK_MODEL.replace('/', '__')}_hybrid_rerank.jsonl",
            "query",
        ),
        (
            "Rerank: contextual_hybrid_rerank (per query)",
            RERANK_MODEL,
            cache_dir
            / "rerank"
            / f"{RERANK_MODEL.replace('/', '__')}_contextual_hybrid_rerank.jsonl",
            "query",
        ),
    )
    for label, model, path, unit in cost_specs:
        cost, count = _sum_cache_cost(path)
        unit_cost = f"${cost / count:.5f}/{unit}" if count else "—"
        out.append(f"| {label} | `{model}` | {count} | ${cost:.4f} | {unit_cost} |")

    # 4. Error-analysis query flips
    eval_path = DEFAULT_DATA_DIR / EVAL_FILE
    if eval_path.exists():
        queries = {q.query_id: q.text for q in load_queries(eval_path)}
        by_qid: dict[tuple[str, str], dict[int, dict[str, str]]] = {
            k: {int(r["query_id"]): r for r in rs} for k, rs in by_mt.items()
        }
        out.extend(["", "## Error analysis (query-level flips)", ""])
        comparisons = (
            (
                "`voyage-4` vector → contextual_vector (Pass@20)",
                MAIN_EMBED_MODEL,
                "vector",
                "contextual_vector",
                "pass_at_20",
            ),
            (
                "`voyage-4` vector → hybrid (Pass@5)",
                MAIN_EMBED_MODEL,
                "vector",
                "hybrid",
                "pass_at_5",
            ),
            (
                "`voyage-4` contextual_hybrid → + rerank (Pass@5)",
                MAIN_EMBED_MODEL,
                "contextual_hybrid",
                "contextual_hybrid_rerank",
                "pass_at_5",
            ),
            (
                "`bge-base-en-v1.5` vector → contextual_vector (Pass@20)",
                SWEEP_EMBED_MODEL,
                "vector",
                "contextual_vector",
                "pass_at_20",
            ),
        )
        for label, model, t1, t2, metric in comparisons:
            gained, lost = [], []
            for qid, r1 in by_qid[(model, t1)].items():
                v1, v2 = float(r1[metric]), float(by_qid[(model, t2)][qid][metric])
                if v2 > v1:
                    gained.append((qid, v1, v2, queries[qid]))
                elif v2 < v1:
                    lost.append((qid, v1, v2, queries[qid]))
            out.append(f"- **{label}:** `+{len(gained)}` improved, `-{len(lost)}` regressed")
            for qid, v1, v2, text in gained[:2]:
                out.append(f"  - Gain (Q{qid}, {v1:.2f} → {v2:.2f}): *{text}*")
            for qid, v1, v2, text in lost[:1]:
                out.append(f"  - Loss (Q{qid}, {v1:.2f} → {v2:.2f}): *{text}*")

    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Print a Markdown report for a benchmark run.")
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=None,
        help="Path to results/<run_id>/ (defaults to the latest non-smoke run).",
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path("results"),
        help="Parent results directory used when --run-dir is omitted.",
    )
    args = parser.parse_args()
    run_dir = args.run_dir or _latest_run_dir(args.results_dir)
    print(generate_report(run_dir))


if __name__ == "__main__":
    main()
