# Full results

Full benchmark tables, bootstrap confidence intervals, API costs, query-flip error analysis, and reproduction commands for `postgres-rag-retrieval-bench` (for a high-level summary, see the [README](../README.md)). Experimental rules and SQL details live in [docs/methodology.md](methodology.md). Scope decisions are in [docs/adr/0001-replicate-contextual-retrieval.md](adr/0001-replicate-contextual-retrieval.md). Domain terms are defined in [GLOSSARY.md](../GLOSSARY.md).

This report tests Anthropic's Contextual Retrieval ladder inside stock Postgres 17 with `pgvector` 0.8.1 on the Claude cookbook's codebase dataset (737 chunks from 90 files across 9 repositories, 248 evaluation queries). Every technique runs against the same Postgres table so each step's retrieval gain, query latency, and dollar cost can be measured independently.

All numbers below come from run [`results/2026-11-29T03-03-34Z/per_query.csv`](../results/2026-11-29T03-03-34Z/per_query.csv) and its environment snapshot [`results/2026-11-29T03-03-34Z/env.json`](../results/2026-11-29T03-03-34Z/env.json).

## Results

### Pass@k, 95% bootstrap confidence intervals, and latency

Every Pass@k number is the mean over all 248 queries with 95% bootstrap confidence intervals in brackets. SQL latency is the median (`p50`) across queries on local Docker Postgres after cache warmup. Rerank latency is the median end-to-end network call to OpenRouter for `cohere/rerank-v3.5`.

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

![Haiku contextualization delivers the biggest retrieval gain](../results/summary.png)

Left panel: monotonic retrieval ladder for `mongodb/voyage-4` across Pass@5, Pass@10, and Pass@20. Right panel: Pass@20 sweep comparing `mongodb/voyage-4` against `baai/bge-base-en-v1.5` before and after chunk contextualization.

### Step gains vs. the Claude cookbook (percentage points)

Because the cookbook embeds with `voyage-2` (unavailable on OpenRouter) and starts from a lower baseline (80.92% / 87.15% / 90.06%), step gains are the comparable numbers rather than raw Pass@k scores.

| Step | This benchmark (`voyage-4`) Δ5 / Δ10 / Δ20 | Cookbook (`voyage-2`) Δ5 / Δ10 / Δ20 |
| :--- | ---: | ---: |
| Vector to contextual vector | +3.12 / +3.78 / +3.32 | +7.20 / +5.19 / +4.23 |
| Contextual vector to contextual hybrid | +0.13 / +0.00 / +0.00 | +0.74 / -0.03 / +0.94 |
| Contextual hybrid to + rerank | +2.41 / +0.17 / +0.77 | +3.29 / +2.95 / +2.22 |
| Full ladder (vector to contextual hybrid + rerank) | +5.67 / +3.95 / +4.09 | +11.23 / +8.11 / +7.39 |

The cookbook reranks contextual vector results with `rerank-english-v3.0` and reaches 92.15% / 95.26% / 97.45%. This pipeline reranks the top 100 contextual hybrid results with `cohere/rerank-v3.5` and reaches 91.87% / 95.46% / 98.08%.

![Postgres FTS trails Elasticsearch BM25 on code; Cohere reranking trades ~830 ms for top-5 precision](../results/step_gains_and_latency.png)

Left panel: Pass@20 delta per stage compared against the cookbook's Elasticsearch BM25 pipeline. Right panel: median end-to-end query latency for `mongodb/voyage-4`.

### Measured API cost (from OpenRouter usage logs)

| Component | Model | Records | Total cost | Unit cost |
| :--- | :--- | ---: | ---: | ---: |
| Chunk contexts (one-off, prompt-cached) | `anthropic/claude-haiku-5.5` | 737 | $0.1433 | $0.00019/chunk |
| Embeddings (one-off) | `mongodb/voyage-4` | 1,706 | $0.0191 | $0.00001/text |
| Embeddings sweep (one-off) | `baai/bge-base-en-v1.5` | 1,706 | $0.0019 | $0.000001/text |
| Rerank: `hybrid_rerank` (per query) | `cohere/rerank-v3.5` | 248 | $0.5710 | $0.00230/query |
| Rerank: `contextual_hybrid_rerank` (per query) | `cohere/rerank-v3.5` | 248 | $0.5250 | $0.00212/query |

### Query-flip error analysis

- **Exact keyword rescue (`voyage-4` vector to hybrid, Pass@5):** 1 query improved and 0 regressed. Q79 (*`What is a known caveat with "threadsafe" style death tests?`*) jumped from `0.00` to `1.00` because `"threadsafe"` matched directly in Postgres full-text search (FTS).
- **Document context rescue (`voyage-4` vector to contextual vector, Pass@20):** 18 queries improved and 1 regressed. For example, Q60 (*`What encryption schemes do the tests cover?`*) moved from `0.00` to `1.00`. On `baai/bge-base-en-v1.5`, contextualization improved 48 queries and regressed only 2.
- **Rerank precision and recovery (`voyage-4` contextual hybrid to + rerank, Pass@5):** 13 queries improved and 5 regressed. Reranking rescued Q44 (*`What is the purpose of the getTarget method?`*), which was the sole Pass@20 regression from contextualization, back to `1.00` in the top 5.

## What this does and does not show

- Stock Postgres full-text search uses `ts_rank_cd` over a Generalized Inverted Index (GIN), not BM25. Keyword and hybrid scores are therefore not a like-for-like match with the cookbook's Elasticsearch BM25.
- The reranker is `cohere/rerank-v3.5` over the top 100 fused hybrid results. The cookbook uses `rerank-english-v3.0` over contextual vector results.
- The cookbook embeds with `voyage-2`, which OpenRouter does not serve. Because this benchmark embeds with `voyage-4`, absolute scores differ and step gains are the comparable metric.
- `baai/bge-base-en-v1.5` has a 512-token context window. Chunks exceeding 512 tokens (mostly contextualized code chunks) were progressively truncated before embedding.
- Reranking only reorders the top 100 hybrid results. It cannot recover golden chunks that hybrid retrieval missed.
- Hosted models on OpenRouter cannot be pinned to immutable weights. Results are tied to the run date (`2026-11-29`).
- This benchmark covers one codebase dataset of 737 chunks. Results describe this scale and domain only.
- Docker Desktop on macOS adds a virtual machine (VM) layer to SQL latency. Rerank latency is dominated by OpenRouter network round trips.

## Method summary

Full experimental rules are in [docs/methodology.md](methodology.md). Key differences from the Claude cookbook:

| Cookbook | This project |
| :--- | :--- |
| Elasticsearch BM25 | Postgres full-text search (`tsvector`, GIN, `ts_rank_cd`), not true BM25 |
| `voyage-2` embeddings | `mongodb/voyage-4` plus a sweep with `baai/bge-base-en-v1.5` |
| Weighted rank fusion (0.8 / 0.2) | Same formula in one SQL query over 150 vector + 150 keyword candidates |
| Claude Haiku chunk contexts | `anthropic/claude-haiku-5.5` with prompt caching |
| Cohere `rerank-english-v3.0` on contextual vector | `cohere/rerank-v3.5` on top 100 fused results |
| Pass@5/10/20 on 248 codebase queries | Same dataset (commit `8ad5de64`) and metric with 95% bootstrap CIs |

## Reproduce

Contexts (`cache/llm/`) and rerank outputs (`cache/rerank/`) are committed so the ladder can be re-evaluated without repeating those API calls. Embeddings are cached locally in `cache/embeddings/` (gitignored) and cost under $0.03 to rebuild.

```bash
make hooks                          # once per clone: lint and tests before push
make up                             # start pinned Postgres 17 + pgvector and record env.json
make test                           # unit tests and Postgres integration tests
uv run python -m bench.run          # run the full ladder (reuses committed caches)
uv run python -m bench.report       # regenerate Markdown tables and error analysis
python3 scripts/plot_results.py     # regenerate results/*.png charts (requires matplotlib)
```

## Sources and credits

- [Introducing Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) (Anthropic, September 19, 2024): original findings tested here.
- [Enhancing RAG with Contextual Retrieval](https://platform.claude.com/cookbook/capabilities-contextual-embeddings-guide) (Claude cookbook, MIT license): source of the 737-chunk codebase dataset and 248 evaluation queries.
- [Retrieval Augmented Generation guide](https://github.com/anthropics/claude-cookbooks/blob/main/capabilities/retrieval_augmented_generation/guide.ipynb) (Claude cookbook) and [A New Document Summary Index for LLM-powered QA Systems](https://www.llamaindex.ai/blog/a-new-document-summary-index-for-llm-powered-qa-systems-9a32ece2f9ec) (LlamaIndex): reference designs for future summary-index extensions.
