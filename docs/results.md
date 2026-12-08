# Full Methodology and Results

Full benchmark tables across all 10 runs, 95% bootstrap confidence intervals, API cost logs, and reproduction steps for the PostgreSQL Contextual Retrieval benchmark. See the [README](../README.md) for the main summary and conclusions. The benchmark design and evaluation rules are in [docs/methodology.md](methodology.md), scope decisions in [docs/adr/0001-replicate-contextual-retrieval.md](adr/0001-replicate-contextual-retrieval.md), and term definitions in [GLOSSARY.md](../GLOSSARY.md).

## Test Environment

- **Database:** PostgreSQL 17 with `pgvector` 0.8.1 in local Docker
- **Dataset:** 737 code chunks across 90 files and 9 repositories with 248 evaluation queries (Claude cookbook commit `8ad5de64`)
- **Models:** `mongodb/voyage-4`, `baai/bge-base-en-v1.5`, `anthropic/claude-haiku-5.5`, and `cohere/rerank-v3.5` via OpenRouter
- **Run artifacts:** [`results/2026-11-29T03-03-34Z/per_query.csv`](../results/2026-11-29T03-03-34Z/per_query.csv) and [`results/2026-11-29T03-03-34Z/env.json`](../results/2026-11-29T03-03-34Z/env.json)

## Benchmark Tables

### Pass@k, 95% Bootstrap Confidence Intervals, and Latency

Mean Pass@k over 248 queries with 95% bootstrap CIs in brackets; `SQL p50` is median local Docker PostgreSQL latency after warmup; `Rerank p50` is median OpenRouter network time for `cohere/rerank-v3.5`.

| Model | Technique | Pass@5 | Pass@10 | Pass@20 | SQL p50 | Rerank p50 |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `mongodb/voyage-4` | `vector` | 86.20% [82.1, 90.0] | 91.52% [88.2, 94.4] | 93.99% [91.3, 96.4] | 1.50 ms | n/a |
| `mongodb/voyage-4` | `contextual_vector` | 89.33% [85.6, 92.8] | 95.30% [92.7, 97.5] | 97.31% [95.3, 99.0] | 1.49 ms | n/a |
| `mongodb/voyage-4` | `hybrid` | 86.61% [82.6, 90.3] | 91.52% [88.2, 94.4] | 93.99% [91.3, 96.4] | 1.77 ms | n/a |
| `mongodb/voyage-4` | `contextual_hybrid` | 89.46% [85.8, 92.9] | 95.30% [92.7, 97.5] | 97.31% [95.3, 99.0] | 2.21 ms | n/a |
| `mongodb/voyage-4` | `hybrid_rerank` | 87.78% [83.8, 91.4] | 91.60% [88.3, 94.5] | 94.50% [92.0, 96.8] | 1.75 ms | 684 ms |
| `mongodb/voyage-4` | `contextual_hybrid_rerank` | **91.87%** [88.6, 94.8] | **95.46%** [92.9, 97.6] | **98.08%** [96.3, 99.5] | 1.81 ms | 829 ms |
| `baai/bge-base-en-v1.5` | `vector` | 68.28% [62.6, 73.8] | 75.36% [70.1, 80.3] | 80.05% [75.2, 84.6] | 1.31 ms | n/a |
| `baai/bge-base-en-v1.5` | `contextual_vector` | 84.46% [80.2, 88.5] | 90.19% [86.6, 93.5] | 94.66% [91.8, 97.1] | 1.30 ms | n/a |
| `baai/bge-base-en-v1.5` | `hybrid` | 68.69% [63.0, 74.1] | 75.36% [70.1, 80.3] | 80.05% [75.2, 84.6] | 1.59 ms | n/a |
| `baai/bge-base-en-v1.5` | `contextual_hybrid` | 84.59% [80.4, 88.6] | 90.59% [87.1, 93.8] | 94.66% [91.8, 97.1] | 2.02 ms | n/a |

### Step Gains vs. the Claude Cookbook (Percentage Points)

The cookbook embeds with `voyage-2` (80.92% / 87.15% / 90.06% baseline, 92.15% / 95.26% / 97.45% final with `rerank-english-v3.0`), so step deltas are the comparable numbers.

| Step | This benchmark (`voyage-4`) Δ5 / Δ10 / Δ20 | Cookbook (`voyage-2`) Δ5 / Δ10 / Δ20 |
| :--- | ---: | ---: |
| Vector to contextual vector | +3.12 / +3.78 / +3.32 | +7.20 / +5.19 / +4.23 |
| Contextual vector to contextual hybrid | +0.13 / +0.00 / +0.00 | +0.74 / -0.03 / +0.94 |
| Contextual hybrid to rerank | +2.41 / +0.17 / +0.77 | +3.29 / +2.95 / +2.22 |
| Full ladder (vector to contextual hybrid rerank) | +5.67 / +3.95 / +4.09 | +11.23 / +8.11 / +7.39 |

### Measured API Cost (OpenRouter Usage Logs)

| Component | Model | Records | Total cost | Unit cost |
| :--- | :--- | ---: | ---: | ---: |
| Chunk contexts (one time with prompt caching) | `anthropic/claude-haiku-5.5` | 737 | $0.1433 | $0.00019/chunk |
| Embeddings (one time) | `mongodb/voyage-4` | 1,706 | $0.0191 | $0.00001/text |
| Embeddings sweep (one time) | `baai/bge-base-en-v1.5` | 1,706 | $0.0019 | $0.000001/text |
| Rerank: `hybrid_rerank` (per query) | `cohere/rerank-v3.5` | 248 | $0.5710 | $0.00230/query |
| Rerank: `contextual_hybrid_rerank` (per query) | `cohere/rerank-v3.5` | 248 | $0.5250 | $0.00212/query |

### Error Analysis by Query

- **Exact keyword rescue (`voyage-4` vector to hybrid, Pass@5):** 1 improved, 0 regressed. Q79 (*`What is a known caveat with "threadsafe" style death tests?`*) jumped `0.00 → 1.00` via PostgreSQL FTS.
- **Document context rescue (`voyage-4` vector to contextual vector, Pass@20):** 18 improved, 1 regressed (e.g., Q60 *`What encryption schemes do the tests cover?`* `0.00 → 1.00`). On `baai/bge-base-en-v1.5`, 48 improved and 2 regressed.
- **Rerank recovery (`voyage-4` contextual hybrid to rerank, Pass@5):** 13 improved, 5 regressed; rescued Q44 (*`What is the purpose of the getTarget method?`*, the sole Pass@20 regression from contextualization) back to `1.00` in top 5.

## Protocol Differences vs. Cookbook

| Cookbook | This project |
| :--- | :--- |
| Elasticsearch BM25 | PostgreSQL full-text search (`tsvector`, GIN, `ts_rank_cd`), not true BM25 |
| `voyage-2` embeddings | `mongodb/voyage-4` plus a sweep with `baai/bge-base-en-v1.5` |
| Weighted rank fusion (0.8 / 0.2) | Same formula in one SQL query over 150 vector and 150 keyword candidates |
| Claude Haiku chunk contexts | `anthropic/claude-haiku-5.5` with prompt caching |
| Cohere `rerank-english-v3.0` on contextual vector | `cohere/rerank-v3.5` on top 100 fused results |
| Pass@5/10/20 on 248 codebase queries | Same dataset (commit `8ad5de64`) and metric with 95% bootstrap CIs |

## Reproduce

Contexts (`cache/llm/`) and rerank outputs (`cache/rerank/`) are committed. Embeddings are cached locally in `cache/embeddings/` (gitignored, under $0.03 to rebuild).

```bash
make hooks                          # once per clone: lint and tests before push
make up                             # start pinned PostgreSQL 17 and pgvector and record env.json
make test                           # unit tests and PostgreSQL integration tests
uv run python -m bench.run          # run the full ladder (reuses committed caches)
uv run python -m bench.report       # regenerate Markdown tables and error analysis
python3 scripts/plot_results.py     # regenerate results/*.png charts (requires matplotlib)
```

## Sources and Credits

- [Introducing Contextual Retrieval](https://www.anthropic.com/research/contextual-retrieval) (Anthropic, September 19, 2024).
- [Enhancing RAG with Contextual Retrieval](https://platform.claude.com/cookbook/capabilities-contextual-embeddings-guide) (Claude cookbook, MIT license): dataset of 737 chunks and 248 evaluation queries.
- [Retrieval Augmented Generation guide](https://github.com/anthropics/claude-cookbooks/blob/main/capabilities/retrieval_augmented_generation/guide.ipynb) (Claude cookbook) and [A New Document Summary Index for LLM-powered QA Systems](https://www.llamaindex.ai/blog/a-new-document-summary-index-for-llm-powered-qa-systems-9a32ece2f9ec) (LlamaIndex).
