#!/usr/bin/env python3
"""Generate publication-grade summary charts from committed per_query.csv results.

Reads:
  - results/2026-11-29T03-03-34Z/per_query.csv

Writes:
  - results/summary.png (Voyage-4 retrieval ladder & BGE vs. Voyage-4 Pass@20 sweep)
  - results/step_gains_and_latency.png (Step gains vs. cookbook & p50 latency trade-off)
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

import matplotlib.pyplot as plt
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO_ROOT / "results"
CSV_PATH = RESULTS_DIR / "2026-11-29T03-03-34Z" / "per_query.csv"

BLUE = "#2563EB"
TEAL = "#0F766E"
AMBER = "#D97706"
SLATE = "#94A3B8"

plt.rcParams.update(
    {
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#CBD5E1",
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": "#F1F5F9",
        "grid.linewidth": 0.9,
        "font.sans-serif": ["Inter", "Helvetica Neue", "DejaVu Sans"],
        "font.size": 10.5,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
    }
)


def load_summary(path: Path) -> dict[tuple[str, str], dict[str, float]]:
    buckets: dict[tuple[str, str], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    with path.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            key = (row["embed_model"], row["technique"])
            buckets[key]["p5"].append(float(row["pass_at_5"]) * 100.0)
            buckets[key]["p10"].append(float(row["pass_at_10"]) * 100.0)
            buckets[key]["p20"].append(float(row["pass_at_20"]) * 100.0)
            if row["sql_ms"]:
                buckets[key]["sql_ms"].append(float(row["sql_ms"]))
            if row["rerank_ms"]:
                buckets[key]["rerank_ms"].append(float(row["rerank_ms"]))

    out: dict[tuple[str, str], dict[str, float]] = {}
    for key, vals in buckets.items():
        out[key] = {
            "p5": mean(vals["p5"]),
            "p10": mean(vals["p10"]),
            "p20": mean(vals["p20"]),
            "sql_p50": median(vals["sql_ms"]) if vals["sql_ms"] else 0.0,
            "rerank_p50": median(vals["rerank_ms"]) if vals["rerank_ms"] else 0.0,
        }
    return out


def plot_summary(stats: dict[tuple[str, str], dict[str, float]]) -> None:
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(13.0, 5.0), gridspec_kw={"width_ratios": [1.35, 1]}
    )
    fig.subplots_adjust(wspace=0.32, top=0.79, bottom=0.16, left=0.07, right=0.94)

    ladder = [
        ("vector", "Vector\n(baseline)"),
        ("contextual_vector", "+ Contextual\nchunks"),
        ("contextual_hybrid", "+ Postgres\nhybrid FTS"),
        ("contextual_hybrid_rerank", "+ Cohere\nrerank"),
    ]
    x = np.arange(len(ladder))
    p5 = [stats[("mongodb/voyage-4", k)]["p5"] for k, _ in ladder]
    p10 = [stats[("mongodb/voyage-4", k)]["p10"] for k, _ in ladder]
    p20 = [stats[("mongodb/voyage-4", k)]["p20"] for k, _ in ladder]

    ax1.plot(x, p20, marker="o", linewidth=2.4, color=BLUE)
    ax1.plot(x, p10, marker="s", linewidth=2.0, color=TEAL)
    ax1.plot(x, p5, marker="^", linewidth=2.0, color=AMBER)

    ax1.set_xticks(x, [lbl for _, lbl in ladder], fontsize=9.2)
    ax1.set_ylabel("Retrieval score (%)")
    ax1.set_ylim(84, 100.5)
    ax1.set_xlim(-0.25, len(ladder) - 0.15)
    ax1.set_title("Voyage-4 retrieval ladder (Pass@5, 10, 20)", loc="left", pad=10)
    ax1.grid(axis="x", visible=False)

    end_labels = [
        (p20[-1], f"Pass@20  {p20[-1]:.1f}%", BLUE),
        (p10[-1], f"Pass@10  {p10[-1]:.1f}%", TEAL),
        (p5[-1], f"Pass@5   {p5[-1]:.1f}%", AMBER),
    ]
    for y_val, text, color in end_labels:
        ax1.text(
            x[-1] + 0.10,
            y_val,
            text,
            va="center",
            ha="left",
            fontsize=9,
            color=color,
            fontweight="bold",
        )

    for idx in (0, 1):
        ax1.text(
            x[idx],
            p20[idx] + 0.45,
            f"{p20[idx]:.1f}%",
            ha="center",
            va="bottom",
            fontsize=8.8,
            color=BLUE,
        )
        ax1.text(
            x[idx],
            p5[idx] - 0.85,
            f"{p5[idx]:.1f}%",
            ha="center",
            va="top",
            fontsize=8.8,
            color=AMBER,
        )

    sweep_labels = ["Vector\n(raw)", "Contextual\nvector", "Contextual\nhybrid"]
    sx = np.arange(len(sweep_labels))
    w = 0.34
    v4_p20 = [
        stats[("mongodb/voyage-4", "vector")]["p20"],
        stats[("mongodb/voyage-4", "contextual_vector")]["p20"],
        stats[("mongodb/voyage-4", "contextual_hybrid")]["p20"],
    ]
    bge_p20 = [
        stats[("baai/bge-base-en-v1.5", "vector")]["p20"],
        stats[("baai/bge-base-en-v1.5", "contextual_vector")]["p20"],
        stats[("baai/bge-base-en-v1.5", "contextual_hybrid")]["p20"],
    ]

    b1 = ax2.bar(sx - w / 2, v4_p20, width=w, color=SLATE, label="voyage-4")
    b2 = ax2.bar(sx + w / 2, bge_p20, width=w, color=BLUE, label="bge-base-en-v1.5")
    ax2.set_xticks(sx, sweep_labels)
    ax2.set_ylabel("Pass@20 (%)")
    ax2.set_ylim(74, 106)
    ax2.set_title("Contextualized BGE (+14.6 pts) beats raw Voyage-4", loc="left", pad=10)
    ax2.grid(axis="x", visible=False)
    ax2.legend(frameon=False, loc="upper left", ncol=2, fontsize=9)

    for grp in (b1, b2):
        for bar in grp:
            v = bar.get_height()
            ax2.text(
                bar.get_x() + bar.get_width() / 2,
                v + 0.5,
                f"{v:.1f}%",
                ha="center",
                va="bottom",
                fontsize=8.5,
                color="#1E293B",
            )

    title = (
        "Haiku contextualization delivers the biggest retrieval gain "
        "($0.14 one-off, 0 ms query latency)"
    )
    subtitle = (
        "248 codebase queries (737 chunks) in Postgres 17 + pgvector 0.8.1 · "
        "stock Postgres FTS adds 0.0–0.4 pts; Cohere rerank lifts Pass@5 to 91.9%"
    )
    fig.suptitle(title, x=0.05, y=0.95, ha="left", fontsize=13, fontweight="bold", color="#0F172A")
    fig.text(0.05, 0.88, subtitle, ha="left", fontsize=9.3, color="#475569")

    out_path = RESULTS_DIR / "summary.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight", facecolor="white", pad_inches=0.2)
    plt.close(fig)


def plot_step_gains_and_latency(stats: dict[tuple[str, str], dict[str, float]]) -> None:
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(12.8, 4.6), gridspec_kw={"width_ratios": [1.15, 1]}
    )
    fig.subplots_adjust(wspace=0.45, top=0.78, bottom=0.16, left=0.08, right=0.95)

    def v4(tech: str) -> float:
        return stats[("mongodb/voyage-4", tech)]["p20"]

    steps = [
        "+ Contextual\n(vs. vector)",
        "+ Hybrid FTS\n(vs. contextual)",
        "+ Rerank\n(vs. ctx hybrid)",
    ]
    ours_d20 = [
        v4("contextual_vector") - v4("vector"),
        v4("contextual_hybrid") - v4("contextual_vector"),
        v4("contextual_hybrid_rerank") - v4("contextual_hybrid"),
    ]
    cookbook_d20 = [4.23, 0.94, 2.22]

    x = np.arange(len(steps))
    w = 0.34
    b1 = ax1.bar(x - w / 2, ours_d20, width=w, color=BLUE, label="Ours (Postgres FTS, voyage-4)")
    b2 = ax1.bar(
        x + w / 2,
        cookbook_d20,
        width=w,
        color=SLATE,
        label="Cookbook (Elasticsearch BM25, voyage-2)",
    )
    ax1.set_xticks(x, steps, fontsize=9)
    ax1.set_ylabel("Pass@20 gain (percentage points)")
    ax1.set_ylim(0, 5.2)
    ax1.set_title("Step gains vs. Claude cookbook (Pass@20)", loc="left", pad=10)
    ax1.grid(axis="x", visible=False)
    ax1.legend(frameon=False, loc="upper right", fontsize=8.8)

    for grp in (b1, b2):
        for bar in grp:
            v = bar.get_height()
            ax1.text(
                bar.get_x() + bar.get_width() / 2,
                v + 0.12,
                f"+{v:.2f}",
                ha="center",
                va="bottom",
                fontsize=8.5,
                color="#1E293B",
            )

    def total_ms(tech: str) -> float:
        row = stats[("mongodb/voyage-4", tech)]
        return row["sql_p50"] + row["rerank_p50"]

    lat_items = [
        ("Vector (SQL)", total_ms("vector"), TEAL),
        ("Contextual vector (SQL)", total_ms("contextual_vector"), TEAL),
        ("Hybrid FTS (SQL)", total_ms("hybrid"), TEAL),
        ("Contextual hybrid (SQL)", total_ms("contextual_hybrid"), TEAL),
        ("Hybrid + rerank", total_ms("hybrid_rerank"), AMBER),
        ("Contextual hybrid + rerank", total_ms("contextual_hybrid_rerank"), AMBER),
    ]
    labels = [item[0] for item in lat_items][::-1]
    vals = [item[1] for item in lat_items][::-1]
    colors = [item[2] for item in lat_items][::-1]
    y = np.arange(len(labels))

    ax2.barh(y, vals, color=colors, height=0.62)
    ax2.set_yticks(y, labels)
    ax2.set_xlabel("Median query latency (ms, lower is faster)")
    ax2.set_xlim(0, max(vals) * 1.24)
    ax2.set_title("Reranking adds ~685–830 ms over ~2 ms SQL", loc="left", pad=10)
    ax2.grid(axis="y", visible=False)

    for yi, v in zip(y, vals, strict=True):
        txt = f"{v:.2f} ms" if v < 10 else f"{v:,.0f} ms"
        ax2.text(
            v + max(vals) * 0.02,
            yi,
            txt,
            va="center",
            ha="left",
            fontsize=9,
            color="#1E293B",
        )

    title = (
        "Postgres FTS trails Elasticsearch BM25 on code; "
        "Cohere reranking trades ~830 ms for top-5 precision"
    )
    subtitle = (
        "Left: Pass@20 delta per stage · Right: median end-to-end latency on "
        "mongodb/voyage-4 (SQL local Docker + OpenRouter rerank)"
    )
    fig.suptitle(
        title, x=0.05, y=0.95, ha="left", fontsize=12.8, fontweight="bold", color="#0F172A"
    )
    fig.text(0.05, 0.875, subtitle, ha="left", fontsize=9.3, color="#475569")

    out_path = RESULTS_DIR / "step_gains_and_latency.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight", facecolor="white", pad_inches=0.2)
    plt.close(fig)


def main() -> None:
    stats = load_summary(CSV_PATH)
    plot_summary(stats)
    plot_step_gains_and_latency(stats)
    print("Wrote results/summary.png and results/step_gains_and_latency.png")


if __name__ == "__main__":
    main()
