# postgres-rag-retrieval-bench

Can you replicate Anthropic's Contextual Retrieval inside the Postgres database your team already runs? How much retrieval quality does each technique add, and what does it cost in latency and dollars?

This benchmark rebuilds Anthropic's six-step Contextual Retrieval ladder inside stock Postgres 17 with `pgvector` 0.8.1. It evaluates 248 codebase queries over 737 code chunks from the [Claude cookbook](https://platform.claude.com/cookbook/capabilities-contextual-embeddings-guide) (90 files across 9 repositories). Each step adds one change at a time so its retrieval quality, median query latency, and API cost can be measured separately.

## What this benchmark measures

- **Vector search:** converting each code chunk and query into a numeric embedding vector and retrieving the closest matches by cosine similarity in `pgvector`.
- **Contextual chunks:** prepending a short LLM-written summary of where each chunk sits inside its source file before embedding and indexing it.
- **Hybrid search:** combining vector search with Postgres full-text search (FTS) using weighted rank fusion (`0.8 / vector_rank + 0.2 / keyword_rank`) in one SQL query.
- **Reranking:** sending the top 100 retrieved chunks to a dedicated reranker model (`cohere/rerank-v3.5`) to reorder them for higher top-5 precision.
- **Pass@k:** the share of correct ("golden") chunks found in the top `k` results, averaged across all 248 queries.

## Results

Prepending an LLM-written context to each chunk with Claude Haiku 5.5 is the highest-value step ($0.14 one-off, 0 ms extra query latency). On `mongodb/voyage-4`, it lifts Pass@20 from **93.99% to 97.31%** (+3.32 pts) and cuts retrieval failures by **55%**. Stock Postgres full-text search (FTS) barely moves the needle on code (+0.00 to +0.41 pts), while Cohere reranking adds top-5 precision (**91.87% Pass@5**, **98.08% Pass@20**) at a cost of ~829 ms and ~$0.0021 per query.

### Contextual chunks beat upgrading the embedding model

Haiku contextualization pays off even more on smaller open-weight embeddings. On `baai/bge-base-en-v1.5`, Pass@20 jumps from **80.05% to 94.66%** (+14.61 pts). That lets contextualized `bge-base-en-v1.5` beat raw `voyage-4` (93.99%) at one tenth the embedding cost.

![Haiku contextualization delivers the biggest retrieval gain](results/summary.png)

Left: `mongodb/voyage-4` retrieval scores across the monotonic contextual ladder. Right: Pass@20 comparison showing contextualized `bge-base-en-v1.5` surpassing raw `voyage-4`.

| Model | Technique | Pass@5 | Pass@20 | SQL p50 | Rerank p50 |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `mongodb/voyage-4` | `vector` | 86.20% | 93.99% | 1.50 ms | n/a |
| `mongodb/voyage-4` | `contextual_vector` | 89.33% | 97.31% | 1.49 ms | n/a |
| `mongodb/voyage-4` | `contextual_hybrid` | 89.46% | 97.31% | 2.21 ms | n/a |
| `mongodb/voyage-4` | `contextual_hybrid_rerank` | **91.87%** | **98.08%** | 1.81 ms | 829 ms |
| `baai/bge-base-en-v1.5` | `vector` | 68.28% | 80.05% | 1.31 ms | n/a |
| `baai/bge-base-en-v1.5` | `contextual_vector` | 84.46% | 94.66% | 1.30 ms | n/a |

Full 10-row tables with 95% bootstrap confidence intervals, API costs, and all query-flip examples are in [docs/results.md](docs/results.md#results).

### Postgres full-text search vs. Elasticsearch BM25, and the reranking trade-off

Anthropic's cookbook pairs embeddings with Elasticsearch BM25 (the standard keyword ranking function) and reports +0.94 pts at Pass@20 from hybrid fusion. Stock Postgres FTS (`ts_rank_cd` over a Generalized Inverted Index, or GIN, with 0.8 / 0.2 rank fusion) added only +0.41 pts at Pass@5 on raw chunks, +0.13 pts on contextual chunks, and 0.00 pts at Pass@20. It still rescued exact-token queries like Q79 (*`What is a known caveat with "threadsafe" style death tests?`*), which jumped from `0.00` to `1.00` at Pass@5.

Adding `cohere/rerank-v3.5` over the top 100 fused results lifted Pass@5 by +2.41 pts (improving 13 queries, regressing 5) and cut the Pass@20 failure rate to **1.92%**. That precision comes with real runtime cost: local Postgres SQL finishes in 1.5 to 2.2 ms, while the rerank network call adds 684 to 829 ms and ~$0.0021 to $0.0023 per query.

![Postgres FTS trails Elasticsearch BM25 on code; Cohere reranking trades ~830 ms for top-5 precision](results/step_gains_and_latency.png)

Left: Pass@20 step gains compared against the Claude cookbook (`voyage-2` + Elasticsearch BM25). Right: median end-to-end query latency on `mongodb/voyage-4`.

## Limitations

- Stock Postgres keyword search uses `ts_rank_cd`, not true BM25. Hybrid scores are not a like-for-like match with the cookbook's Elasticsearch setup.
- Reranking uses `cohere/rerank-v3.5` over the top 100 hybrid results rather than `rerank-english-v3.0` over contextual vector results. It cannot recover chunks that hybrid retrieval missed.
- OpenRouter does not serve `voyage-2`, so we embed with `voyage-4`. Step gains are the comparable numbers, not raw absolute scores.
- `baai/bge-base-en-v1.5` has a 512-token context window. Longer contextualized code chunks were progressively truncated before embedding.
- Hosted models on OpenRouter cannot be pinned. Results are tied to the run date (`2026-11-29`) and this single 737-chunk codebase dataset.
- Docker Desktop on macOS adds a virtual machine (VM) layer to SQL latency. Rerank latency is mostly network round-trip time.

## How it works

- [`bench/data.py`](bench/data.py) loads the 737 code chunks and 248 queries from the Claude cookbook dataset (MIT license).
- [`bench/openrouter.py`](bench/openrouter.py) calls Claude Haiku 5.5, Voyage-4, BGE, and Cohere through OpenRouter with a JSONL disk cache (`cache/llm/` and `cache/rerank/` are committed).
- [`bench/retrieval.py`](bench/retrieval.py) runs exact `pgvector` cosine scans and single-query Postgres FTS + vector rank fusion (`0.8 / vector_rank + 0.2 / keyword_rank`) against one table.
- [`bench/run.py`](bench/run.py) executes the six-step ladder, writes per-query results to `results/<run_id>/per_query.csv`, and [`bench/report.py`](bench/report.py) computes Pass@k, 95% bootstrap confidence intervals, and query-flip error analysis.

See [docs/results.md](docs/results.md) for full tables and costs, [docs/methodology.md](docs/methodology.md) for experimental rules, [docs/adr/0001-replicate-contextual-retrieval.md](docs/adr/0001-replicate-contextual-retrieval.md) for scope decisions, and [GLOSSARY.md](GLOSSARY.md) for term definitions.

## Setup

```bash
make hooks                       # once per clone: run lint and tests before every push
make up                          # start Postgres 17 + pgvector and record env.json
make test                        # unit tests and Postgres integration tests
uv run python -m bench.run       # run the ladder (reuses committed caches)
uv run python -m bench.report    # regenerate Markdown tables and error analysis
```

See [Reproduce](docs/results.md#reproduce) for cache details and chart regeneration (`python3 scripts/plot_results.py`).

<details>
<summary>Repository layout</summary>

```text
.
├── README.md                                       # Executive summary and setup
├── docs/
│   ├── results.md                                  # Short-paper report: full tables, costs, error analysis, reproduce steps
│   ├── methodology.md                              # Experimental design, SQL rules, and metrics
│   └── adr/0001-replicate-contextual-retrieval.md  # Scope decision record
├── GLOSSARY.md                                     # Retrieval and metric definitions
├── AGENTS.md                                       # Repo conventions and verified commands
├── Makefile                                        # One-command up, test, lint, and hooks entrypoints
├── docker-compose.yml                              # Pinned Postgres 17 + pgvector 0.8.1 container
├── bench/                                          # Dataset loader, OpenRouter client, Postgres retrieval, runner, report
├── scripts/
│   └── plot_results.py                             # Regenerates results/*.png from per_query.csv
├── results/                                        # Committed per_query.csv, env.json, and PNG charts
├── cache/                                          # Committed LLM contexts and rerank responses
└── tests/                                          # Unit and Postgres integration tests
```

</details>

## License

MIT License. See [LICENSE](LICENSE).
