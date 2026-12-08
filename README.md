# PostgreSQL Contextual Retrieval Benchmark

[Retrieval-Augmented Generation (RAG)](https://aws.amazon.com/what-is/retrieval-augmented-generation/) is a technique used for grounding a Large Language Model (LLM) in an authoritative knowledge base outside of its training data before generating a response. Enterprises use RAG to search internal documents or files in a codebase, but splitting files into small chunks strips away surrounding context. This problem becomes particularly apparent as the knowledge base grows and more chunks from different files look similar without their parent document context.

One approach to address this problem is [GraphRAG](https://aws.amazon.com/what-is/graphrag/) where a knowledge graph like [Neo4j](https://neo4j.com/) is layered over embeddings to map relationships between entities and documents so an agent can follow them. [Anthropic's Contextual Retrieval](https://www.anthropic.com/research/contextual-retrieval) takes a simpler approach by prepending a short generated summary to each chunk before embedding and indexing it.

This project tests how much of that gain carries over inside stock [PostgreSQL](https://www.postgresql.org/docs/) 17 with [`pgvector`](https://github.com/pgvector/pgvector) 0.8.1. It does this without adding a separate search engine like [Elasticsearch](https://www.elastic.co/elasticsearch) for keyword search and replicates the evaluation from the [Claude cookbook](https://platform.claude.com/cookbook/capabilities-contextual-embeddings-guide). The dataset contains 737 code chunks from 90 files across 9 repositories and 248 questions about those codebases. The benchmark tests six retrieval configurations by running three stages both with and without contextualizing the chunks. Claude Haiku 5.5 generates and prepends a short summary to each chunk once at index time for the contextualized runs. First it starts with traditional vector search, then runs hybrid search combining vectors with PostgreSQL full-text keyword search, and then finishes with [Cohere rerank](https://cohere.com/rerank) to re-score the top 100 candidate chunks to push the best matches to the top. Retrieval accuracy is measured with Pass@k, which tracks the share of target chunks found in the top `k` results. Additionally, median query latency and API costs through [OpenRouter](https://openrouter.ai/) are tracked across all six configurations.

## Results

Prepending a short statement with Claude Haiku 5.5, such as adding "Part of the `Hash` class in Password4j's `com.password4j` package..." to a standalone `toString()` method chunk, was found to result in the largest improvement for a one time $0.14 indexing cost and 0 ms of extra query latency. Contextualization with `mongodb/voyage-4` embeddings increases Pass@20 from 93.99% to 97.31% and lowers retrieval misses by 55%. With the smaller open weight embedding model (`baai/bge-base-en-v1.5`), Pass@20 increases from 80.05% to 94.66% and outperforms raw `voyage-4` at a tenth of the embedding cost.

Adding stock PostgreSQL full-text search on top of contextualized vectors added only 0.13 points at Pass@5 and none at Pass@20. Out of 248 queries it only improved one exact keyword lookup for `"threadsafe"` death tests from `0.00` to `1.00` at Pass@5. Adding Cohere's reranking model pushed `voyage-4` to 91.87% Pass@5 and 98.08% Pass@20 and traded a median network latency of about `829 ms` and about `$0.0021` per query for higher accuracy in the top 5 results.

The chart and table below show average Pass@k across all 248 questions and median query latency. Timings were measured on PostgreSQL 17 with `pgvector` 0.8.1 running in local Docker where all 737 chunks fit in memory:

![Adding chunk context delivers the highest retrieval gain](results/summary.png)

*The table below shows average Pass@5 and Pass@20 accuracy along with median PostgreSQL query time as SQL Latency and Cohere network time as Rerank Latency. Rerank Latency is only shown for the reranking stage because only that stage sends the top 100 hybrid results to `cohere/rerank-v3.5` through OpenRouter.*

| Embedding Model | Retrieval Stage | Pass@5 | Pass@20 | SQL Latency | Rerank Latency |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `mongodb/voyage-4` | Vector search | 86.20% | 93.99% | 1.50 ms | — |
| `mongodb/voyage-4` | Contextual vector | 89.33% | 97.31% | 1.49 ms | — |
| `mongodb/voyage-4` | Contextual hybrid | 89.46% | 97.31% | 2.21 ms | — |
| `mongodb/voyage-4` | Contextual hybrid + rerank | 91.87% | 98.08% | 1.81 ms | 829 ms |
| `baai/bge-base-en-v1.5` | Vector search | 68.28% | 80.05% | 1.31 ms | — |
| `baai/bge-base-en-v1.5` | Contextual vector | 84.46% | 94.66% | 1.30 ms | — |


## Comparison to Anthropic's Results

In the Claude cookbook (using `voyage-2` and Elasticsearch [BM25](https://en.wikipedia.org/wiki/Okapi_BM25)), Pass@20 rose from `90.06%` to `97.45%` with `+4.23` points from chunk context, `+0.94` from Elasticsearch BM25, and `+2.22` from reranking. In stock PostgreSQL with `voyage-4`, Pass@20 started higher at `93.99%` and finished at `98.08%`, capturing most of its gain from chunk context (`+3.32` points), `0.00` from stock PostgreSQL's built-in keyword scorer `ts_rank_cd` over a [GIN](https://www.postgresql.org/docs/current/gin.html) inverted index, and `+0.77` from reranking.

The broader takeaway is that using a separate search engine like Elasticsearch or a more expensive embedding model is not necessary to get most of the value out of Contextual Retrieval. Embedding all chunks and queries with `bge-base-en-v1.5` cost `$0.0019` compared to `$0.0191` for `voyage-4`, and the cheaper model still beat raw `voyage-4` once Haiku context was added at index time. Paying only once at index time keeps queries under `2 ms` inside stock PostgreSQL, whereas Cohere's reranking model adds a recurring network cost on every query that only pays off when accuracy in the top 5 results is worth the latency.

## Limitations

- This benchmark does not evaluate GraphRAG or compare PostgreSQL Contextual Retrieval against a knowledge graph on questions that span multiple files.
- Reranking with `cohere/rerank-v3.5` only reorders the top 100 hybrid results returned by PostgreSQL and cannot recover target chunks missed upstream.
- OpenRouter serves `voyage-4` instead of the `voyage-2` model used in the Claude cookbook, and hosted models cannot be pinned to immutable weights.
- `baai/bge-base-en-v1.5` truncates contextualized chunks beyond 512 tokens.
- Docker Desktop on macOS adds a virtual machine layer to local SQL timings.

## Conclusion

Each retrieval stage fits a different workload depending on latency budget, query volume, and how tightly the top results need to match.

- **Contextualized `pgvector` search:** best default for search workloads with strict latency budgets or high query volume because the LLM context cost is paid once at index time while queries stay fast inside stock PostgreSQL.
- **Stock PostgreSQL hybrid search:** skip it unless you add a BM25 extension or need rare exact keyword lookups because PostgreSQL's built-in keyword scoring added almost no recall on this codebase.
- **Cohere reranking:** best added only when accuracy in the top 5 results outweighs extra latency and API spend on each query. This fits workloads like feeding a small LLM context window or answering critical questions rather than interactive autocomplete.

## Setup and Full Data

Requires Docker, `uv`, and Python. Committed caches let you replay the full benchmark locally without spending API credits.

```bash
make hooks                       # once per clone: run lint and tests before every push
make up                          # start PostgreSQL 17 and pgvector and record env.json
make test                        # unit tests and PostgreSQL integration tests
uv run python -m bench.run       # run the benchmark (reuses committed caches)
```

Full benchmark tables with 95% bootstrap confidence intervals, API costs, error analysis for individual queries, and reproduction steps are in [docs/results.md](docs/results.md). The benchmark design and evaluation rules are in [docs/methodology.md](docs/methodology.md), scope decisions are in [docs/adr/0001-replicate-contextual-retrieval.md](docs/adr/0001-replicate-contextual-retrieval.md), and term definitions are in [GLOSSARY.md](GLOSSARY.md).

<details>
<summary>Repository layout</summary>

```text
.
├── README.md                                       # Summary and setup
├── docs/
│   ├── results.md                                  # Full methodology, tables, CIs, costs, and reproduce steps
│   ├── methodology.md                              # Experimental design, SQL rules, and metrics
│   └── adr/0001-replicate-contextual-retrieval.md  # Scope decision record
├── GLOSSARY.md                                     # Retrieval and metric definitions
├── bench/                                          # Dataset loader, OpenRouter client, PostgreSQL retrieval, runner, report
├── scripts/plot_results.py                         # Regenerates results/*.png charts from per_query.csv
├── results/                                        # Committed per_query.csv, env.json, PNG charts, and pipeline.svg
├── cache/                                          # Committed LLM contexts and rerank responses
└── tests/                                          # Unit and PostgreSQL integration tests
```

</details>

## License

MIT License. See [LICENSE](LICENSE).
