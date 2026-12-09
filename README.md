# PostgreSQL Contextual Retrieval Benchmark

Splitting a codebase or document store into small chunks strips away surrounding context. As a repository grows, standalone chunks from different files start to look alike and retrieval accuracy drops. [Anthropic's Contextual Retrieval](https://www.anthropic.com/research/contextual-retrieval) fixes this by using an LLM once at index time to prepend a short summary to each chunk before embedding and indexing it.

This project tests how much of that gain carries over inside stock [PostgreSQL](https://www.postgresql.org/docs/) 17 with [`pgvector`](https://github.com/pgvector/pgvector) 0.8.1 without adding a separate search engine like [Elasticsearch](https://www.elastic.co/elasticsearch). It replicates the evaluation from the [Claude cookbook](https://platform.claude.com/cookbook/capabilities-contextual-embeddings-guide) on 737 code chunks from 90 files across 9 repositories and 248 questions. The benchmark covers 10 runs: six retrieval stages with `mongodb/voyage-4` and four stages with `baai/bge-base-en-v1.5`. Each run tracks Pass@k (the share of target chunks found in the top `k` results) along with median query latency and [OpenRouter](https://openrouter.ai/) API cost.

## Results

Prepending a short summary with Claude Haiku 5.5 delivered the largest accuracy gain for a one-time `$0.14` indexing cost and no extra query latency over raw vector search. For example, adding "Part of the `Hash` class in Password4j's `com.password4j` package..." to a standalone `toString()` chunk makes it unambiguous. With `mongodb/voyage-4`, Pass@20 rose from `93.99%` to `97.31%` (55% fewer missed chunks). With the smaller open-weight model `baai/bge-base-en-v1.5`, Pass@20 jumped from `80.05%` to `94.66%` and beat raw `voyage-4` at a tenth of the embedding cost (`$0.0019` vs. `$0.0191`).

Adding stock PostgreSQL full-text search on top of contextualized vectors added `0.13` points at Pass@5 and `0.00` at Pass@20. Out of 248 queries, it only improved one exact lookup for `"threadsafe"` death tests. Adding [Cohere rerank](https://cohere.com/rerank) (`cohere/rerank-v3.5`) over the top 100 hybrid results pushed `voyage-4` to `91.87%` Pass@5 and `98.08%` Pass@20. That gain cost about `829 ms` of median network latency and `$0.0021` per query.

![Adding chunk context delivers the highest retrieval gain](results/summary.png)

*Selected runs from the 10-run benchmark (all 10 runs and 95% confidence intervals are in [docs/results.md](docs/results.md)). `SQL Latency` is median PostgreSQL execution time in local Docker using an exact scan (no vector index) over 737 in-memory chunks. It excludes query embedding time. `Rerank Latency` is median OpenRouter round-trip time over 50 sampled queries.*

| Embedding Model | Retrieval Stage | Pass@5 | Pass@20 | SQL Latency | Rerank Latency |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `mongodb/voyage-4` | Vector search | 86.20% | 93.99% | 1.50 ms | - |
| `mongodb/voyage-4` | Contextual vector | 89.33% | 97.31% | 1.49 ms | - |
| `mongodb/voyage-4` | Contextual hybrid | 89.46% | 97.31% | 2.21 ms | - |
| `mongodb/voyage-4` | Contextual hybrid + rerank | 91.87% | 98.08% | 1.81 ms | 829 ms |
| `baai/bge-base-en-v1.5` | Vector search | 68.28% | 80.05% | 1.31 ms | - |
| `baai/bge-base-en-v1.5` | Contextual vector | 84.46% | 94.66% | 1.30 ms | - |

## Comparison to Anthropic's Results

In the Claude cookbook (`voyage-2` with Elasticsearch [BM25](https://en.wikipedia.org/wiki/Okapi_BM25)), Pass@20 rose from `90.06%` to `97.45%`. Chunk context added `+4.23` points. BM25 added `+0.94` and reranking added `+2.22`. In stock PostgreSQL with `voyage-4`, Pass@20 started higher at `93.99%` and reached `98.08%`. Chunk context added `+3.32` points. Built-in keyword search added `0.00` and reranking added `+0.77`.

Built-in PostgreSQL full-text search trailed Elasticsearch BM25 for two reasons. First, `ts_rank_cd` over a [GIN](https://www.postgresql.org/docs/current/gin.html) index is not BM25. Second, `websearch_to_tsquery('english', ...)` requires every non-stopword in a natural-language question to appear in the same code chunk. On code queries, that returns few or no keyword candidates.

## Limitations

- Results come from one small codebase dataset of 737 chunks and 248 queries. Gains smaller than 3 to 4 points at Pass@5 fall inside the 95% confidence interval and code search may behave differently from prose documents.
- With 737 chunks PostgreSQL checks every vector in memory without a vector index. Larger databases need an approximate index like HNSW or IVFFlat to stay fast at scale and that can slightly lower recall.
- OpenRouter serves `voyage-4` instead of the cookbook's older `voyage-2`. That raises the starting baseline and leaves less room to improve. Hosted API providers can also update models over time.
- Cohere `rerank-v3.5` only reorders the top 100 results from PostgreSQL and cannot recover chunks PostgreSQL missed. The cookbook uses an older `rerank-english-v3.0` model on vector-only results instead of hybrid results.
- Prepending a summary makes chunks longer and `baai/bge-base-en-v1.5` cuts off any text past 512 tokens. That can drop the end of long code chunks.
- SQL timings were measured in Docker Desktop on macOS. That adds a VM layer and sub-millisecond jitter so treat them as rough local comparisons rather than production Linux latencies.

## When to Use Each Stage

You do not need a separate search engine or an expensive embedding model to get most of the value from Contextual Retrieval. Pick the stage that fits your latency budget and top-5 accuracy bar:

- **Contextualized `pgvector` search:** Best default for most workloads. The LLM context cost is paid once at index time while queries stay fast in stock PostgreSQL. Even a cheap embedding model becomes competitive.
- **Stock PostgreSQL hybrid search:** Skip default `websearch_to_tsquery` + `ts_rank_cd` on natural-language code queries unless you add a BM25 extension or tune query parsing for exact code lookups.
- **Cohere reranking:** Add only when top-5 accuracy outweighs ~830 ms of extra latency and recurring per-query API spend. That fits high-stakes answers or tight LLM context windows rather than interactive search.

## Quickstart

Requires Docker, `uv`, Python, and an `OPENROUTER_API_KEY` in `.env`. LLM contexts and rerank responses are committed in `cache/`. Embeddings are gitignored and cost under `$0.03` to rebuild.

```bash
make up                          # start PostgreSQL 17 + pgvector and record env.json
make test                        # unit tests and PostgreSQL integration tests
uv run python -m bench.run       # run the benchmark (reuses committed LLM/rerank caches)
```

Full tables for all 10 runs (with 95% bootstrap confidence intervals plus API costs and per-query error analysis) are in [docs/results.md](docs/results.md). Benchmark design and SQL rules are in [docs/methodology.md](docs/methodology.md). Scope decisions are in [docs/adr/0001-replicate-contextual-retrieval.md](docs/adr/0001-replicate-contextual-retrieval.md) and term definitions are in [GLOSSARY.md](GLOSSARY.md).

<details>
<summary>Repository layout</summary>

```text
.
├── README.md                                       # Summary and setup
├── docs/
│   ├── results.md                                  # Full tables, CIs, costs, and reproduction steps
│   ├── methodology.md                              # Experimental design, SQL rules, and metrics
│   └── adr/0001-replicate-contextual-retrieval.md  # Scope decision record
├── GLOSSARY.md                                     # Retrieval and metric definitions
├── bench/                                          # Dataset loader, OpenRouter client, Postgres retrieval, runner, report
├── scripts/plot_results.py                         # Regenerates results/*.png charts from per_query.csv
├── results/                                        # Committed per_query.csv, env.json, and PNG charts
├── cache/                                          # Committed LLM contexts and rerank responses
└── tests/                                          # Unit and PostgreSQL integration tests
```

</details>

## License

MIT License. See [LICENSE](LICENSE).
