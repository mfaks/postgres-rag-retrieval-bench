# postgres-rag-retrieval-bench

A replication of Anthropic's Contextual Retrieval in the Postgres a team already runs. How much does each technique add in retrieval quality, and what does it cost in latency and dollars?

Status: complete (`results/2026-11-29T03-03-34Z/`, 248 codebase queries on Postgres 17 + pgvector 0.8.1).

## Results

### Key takeaways
- **Haiku contextualization is the highest-ROI step ($0.14 one-off, 0 ms extra query latency):** on `mongodb/voyage-4`, Pass@20 jumps from **93.99% → 97.31%** (+3.32 pts, cutting retrieval failures by **55%**). On the smaller open model `baai/bge-base-en-v1.5`, Pass@20 jumps **80.05% → 94.66%** (+14.61 pts), outperforming raw `voyage-4`.
- **Stock Postgres FTS (`ts_rank_cd` at 0.8 / 0.2 fusion) barely moved the needle on code:** +0.41 pts Pass@5 on raw chunks (+0.13 pts on contextual chunks) and 0 pts at Pass@20, compared with +0.94 pts Pass@20 for Elasticsearch BM25 in the cookbook.
- **Cohere reranking stacks on top for top-5 precision, at real latency and dollar cost:** `cohere/rerank-v3.5` pushes the full pipeline to **91.87% Pass@5** (+2.41 pts), **95.46% Pass@10**, and **98.08% Pass@20** (1.92% failure rate), adding ~684–829 ms network latency and ~$0.0022/query.

### Pass@k, 95% bootstrap CIs, and latency

| Model | Technique | Pass@5 | Pass@10 | Pass@20 | SQL p50 | Rerank p50 |
|---|---|---:|---:|---:|---:|---:|
| `mongodb/voyage-4` | `vector` | 86.20% [82.1, 90.0] | 91.52% [88.2, 94.4] | 93.99% [91.3, 96.4] | 1.50 ms | — |
| `mongodb/voyage-4` | `contextual_vector` | 89.33% [85.6, 92.8] | 95.30% [92.7, 97.5] | 97.31% [95.3, 99.0] | 1.49 ms | — |
| `mongodb/voyage-4` | `hybrid` | 86.61% [82.6, 90.3] | 91.52% [88.2, 94.4] | 93.99% [91.3, 96.4] | 1.77 ms | — |
| `mongodb/voyage-4` | `contextual_hybrid` | 89.46% [85.8, 92.9] | 95.30% [92.7, 97.5] | 97.31% [95.3, 99.0] | 2.21 ms | — |
| `mongodb/voyage-4` | `hybrid_rerank` | 87.78% [83.8, 91.4] | 91.60% [88.3, 94.5] | 94.50% [92.0, 96.8] | 1.75 ms | 684 ms |
| `mongodb/voyage-4` | `contextual_hybrid_rerank` | **91.87%** [88.6, 94.8] | **95.46%** [92.9, 97.6] | **98.08%** [96.3, 99.5] | 1.81 ms | 829 ms |
| `baai/bge-base-en-v1.5` | `vector` | 68.28% [62.6, 73.8] | 75.36% [70.1, 80.3] | 80.05% [75.2, 84.6] | 1.31 ms | — |
| `baai/bge-base-en-v1.5` | `contextual_vector` | 84.46% [80.2, 88.5] | 90.19% [86.6, 93.5] | 94.66% [91.8, 97.1] | 1.30 ms | — |
| `baai/bge-base-en-v1.5` | `hybrid` | 68.69% [63.0, 74.1] | 75.36% [70.1, 80.3] | 80.05% [75.2, 84.6] | 1.59 ms | — |
| `baai/bge-base-en-v1.5` | `contextual_hybrid` | 84.59% [80.4, 88.6] | 90.59% [87.1, 93.8] | 94.66% [91.8, 97.1] | 2.02 ms | — |

### Step gains vs. Claude cookbook (percentage points)

| Step | Ours (`voyage-4`) Δ5 / Δ10 / Δ20 | Cookbook (`voyage-2`) Δ5 / Δ10 / Δ20 |
|---|---:|---:|
| Vector → Contextual vector | +3.12 / +3.78 / +3.32 | +7.20 / +5.19 / +4.23 |
| Contextual vector → Contextual hybrid | +0.13 / +0.00 / +0.00 | +0.74 / -0.03 / +0.94 |
| Contextual hybrid → + Rerank | +2.41 / +0.17 / +0.77 | +3.29 / +2.95 / +2.22 |
| Full ladder (Vector → Contextual hybrid + rerank) | +5.67 / +3.95 / +4.09 | +11.23 / +8.11 / +7.39 |

*Note: the cookbook reranks contextual vector results with `rerank-english-v3.0`, reaching 92.15% / 95.26% / 97.45% from a lower `voyage-2` baseline (80.92% / 87.15% / 90.06%).*

### Measured API cost (from OpenRouter usage logs)

| Component | Model | Records | Total cost | Unit cost |
|---|---|---:|---:|---:|
| Chunk contexts (one-off, prompt-cached) | `anthropic/claude-haiku-5.5` | 737 | $0.1433 | $0.00019/chunk |
| Embeddings (one-off) | `mongodb/voyage-4` | 1,706 | $0.0191 | $0.00001/text |
| Embeddings sweep (one-off) | `baai/bge-base-en-v1.5` | 1,706 | $0.0019 | $0.000001/text |
| Rerank: `hybrid_rerank` (per query) | `cohere/rerank-v3.5` | 248 | $0.5710 | $0.00230/query |
| Rerank: `contextual_hybrid_rerank` (per query) | `cohere/rerank-v3.5` | 248 | $0.5250 | $0.00212/query |

### Error analysis (notable query flips)
- **Exact keyword rescue (`voyage-4` vector → hybrid, Pass@5):** `+1` improved, `0` regressed — Q79 (*`What is a known caveat with "threadsafe" style death tests?`*) jumped `0.00 → 1.00` because `"threadsafe"` matched directly in Postgres FTS.
- **Document context rescue (`voyage-4` vector → contextual_vector, Pass@20):** `+18` improved, `-1` regressed — e.g. Q60 (*`What encryption schemes do the tests cover?`*, `0.00 → 1.00`). On `bge-base-en-v1.5`, contextualization improved **48 queries** and regressed only **2**.
- **Rerank precision & recovery (`voyage-4` contextual_hybrid → + rerank, Pass@5):** `+13` improved, `-5` regressed — including rescuing Q44 (*`What is the purpose of the getTarget method?`*, the sole Pass@20 regression from contextualization) back to `1.00` in the top 5.

## What this replicates

[Introducing Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) (Anthropic, September 19, 2024) argues that embeddings alone miss exact matches. Its example is a query for "Error code TS-999": an embedding model finds content about error codes in general but can miss the exact `TS-999` match. The post adds three fixes: an LLM-written context for each chunk before indexing, BM25 beside embeddings with rank fusion, and a reranker. Measured as 1 − recall@20 across codebases, fiction, arXiv papers and science papers, the full pipeline cut retrieval failures from 5.7% to 1.9%. The post reports that the gains stack.

This project rebuilds that ladder one step at a time, inside one stock Postgres, on the cookbook's own dataset. Each step's gain and cost can be read off separately and set next to the cookbook's gain for the same step.

| Cookbook | This project |
|---|---|
| Elasticsearch BM25 | Postgres full-text search (`tsvector`, GIN, `ts_rank_cd`). Not true BM25. |
| `voyage-2` embeddings | `voyage-4`, plus a sweep with the small open model `bge-base-en-v1.5` |
| Weighted rank fusion (0.8 / 0.2) | The same formula, in one SQL query |
| Contexts written by Claude Haiku | Claude Haiku 5.5 with prompt caching |
| Cohere `rerank-english-v3.0` over contextual vector results | Cohere `rerank-v3.5` over the top 100 fused results |
| Pass@5/10/20 on 248 codebase queries | The same dataset and metric, with bootstrap confidence intervals |

Every model runs through OpenRouter, so one API key covers the project.

**Not covered.** A second database or dataset, local models, answer generation, RAG frameworks, true BM25, and scale beyond 737 chunks.

## Sources and inspiration

- [Introducing Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) (Anthropic, 2024): the findings this project tests.
- [Enhancing RAG with Contextual Retrieval](https://platform.claude.com/cookbook/capabilities-contextual-embeddings-guide) (Claude cookbook): the runnable version of the post, and the source of the dataset. It uses 737 chunks from 90 files in 9 repositories, and 248 queries, and reports Pass@5/10/20 at each stage: baseline, contextual embeddings, contextual BM25 hybrid and reranking. It also gives the cost of contextualizing chunks with prompt caching.
- [Retrieval Augmented Generation guide](https://github.com/anthropics/claude-cookbooks/blob/main/capabilities/retrieval_augmented_generation/guide.ipynb) (Claude cookbook): a RAG eval over the Claude docs with 100 synthetic questions. It scores retrieval separately from end-to-end answers, then adds summary indexing and reranking with Claude. Inspiration for the summary-index stretch goal.
- [A New Document Summary Index for LLM-powered QA Systems](https://www.llamaindex.ai/blog/a-new-document-summary-index-for-llm-powered-qa-systems-9a32ece2f9ec) (LlamaIndex): an LLM writes a summary for each document, retrieval matches the query against the summaries, and the matching document's chunks are returned. Also inspiration for the stretch goal.

## Design

- **Data:** the cookbook's codebase dataset (737 chunks from 90 files, 248 queries, MIT license).
- **Ladder:** vector → contextual vector → hybrid → contextual hybrid → hybrid + rerank → contextual hybrid + rerank. Each step changes one thing.
- **Embedding sweep:** steps 1 to 4 with `voyage-4` and `bge-base-en-v1.5`, to see whether the gains depend on the model.
- **Metrics:** Pass@5/10/20 with bootstrap confidence intervals, each step's gain next to the cookbook's, p50 SQL latency, rerank latency, and indexing and per-query cost in dollars.
- **Reproducibility:** contexts and rerank results are committed under `cache/`. Embeddings are cached locally and cost well under $1 to rebuild.

Details are in [`docs/methodology.md`](docs/methodology.md). The scope decision is in [`docs/adr/0001-replicate-contextual-retrieval.md`](docs/adr/0001-replicate-contextual-retrieval.md).

## Run

```sh
make hooks                       # once per clone: run lint and tests before every push
make up                          # start Postgres with pgvector and record the environment
make test                        # unit tests and Postgres integration tests
uv run python -m bench.run       # run the ladder (reuses committed caches)
uv run python -m bench.report    # regenerate Markdown tables and error analysis
```

## Limitations

- Keyword search uses `ts_rank_cd`, not BM25, so keyword and hybrid scores are not a like-for-like match with the cookbook.
- The reranker is `rerank-v3.5` over fused results. The cookbook uses `rerank-english-v3.0` over contextual vector results.
- The cookbook embeds with `voyage-2`, which OpenRouter does not serve. This project uses `voyage-4`, so absolute scores differ. Step gains are the comparable numbers.
- `baai/bge-base-en-v1.5` has a 512-token context window; chunks exceeding 512 tokens (mainly contextualized code chunks) were progressively truncated before embedding.
- Reranking only reorders the top 100 hybrid results, so it cannot recover chunks hybrid search missed.
- Hosted models cannot be pinned. Results are tied to the run date.
- One dataset of 737 chunks. Results describe this scale and domain only.
- Docker Desktop on macOS adds a VM layer to SQL latency. Rerank latency is mostly network.
