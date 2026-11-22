# 0003. Replicate Contextual Retrieval in stock Postgres

Status: accepted

This is the only ADR in force. It defines the project's scope. ADRs 0001 and 0002 were superseded and deleted. New ADRs start at 0004.

## Decision

The project replicates the technique ladder from Anthropic's Contextual Retrieval post and cookbook in one stock Postgres. It measures what each technique adds in retrieval quality, query latency and dollar cost.

Question: in the Postgres a team already runs, how much does each Contextual Retrieval technique add, and what does it cost?

### Database

- One database: the `pgvector/pgvector` image (tag pinned in `docker-compose.yml`), with no other extensions. Code reads the connection string from `DATABASE_URL`, default `postgresql://bench:bench@localhost:5432/bench`.
- Keyword search: Postgres full-text search with `websearch_to_tsquery`, a GIN index and `ts_rank_cd`. This is not BM25. The cookbook uses Elasticsearch BM25, so keyword and hybrid numbers are not a like-for-like match.
- Vector search: an exact scan with pgvector cosine distance on L2-normalized vectors, with no vector index. At 737 chunks an index changes nothing and an exact scan returns exact neighbours.

### Data

- The cookbook's codebase dataset (MIT license), from `anthropics/claude-cookbooks` at commit `8ad5de647d4f0f50c95d74aabc8aa20a3f70cdd3`, folder `capabilities/contextual-embeddings/data/`. It has 90 files from 9 repositories, split into 737 chunks, and 248 queries. Each query lists its golden chunks: 220 queries have one, 28 have 2 to 7.
- One dataset only. It is the one the cookbook publishes Pass@k for, so every step compares directly.

### Technique ladder

Each row adds one change, so the gain of each step can be read off directly.

| # | Technique |
|---|---|
| 1 | Vector |
| 2 | Contextual vector: an LLM-written context is prepended to each chunk before embedding |
| 3 | Hybrid: vector + full-text search, weighted rank fusion |
| 4 | Contextual hybrid: rows 2 and 3 combined, full-text search also indexes the context |
| 5 | Hybrid + rerank |
| 6 | Contextual hybrid + rerank: the full pipeline |

- Fusion copies the cookbook's `retrieve_advanced`: 150 candidates from each retriever, score = 0.8 / vector rank + 0.2 / keyword rank, ranks starting at 1, in one SQL query. There is no k = 60 constant.
- Reranker: `cohere/rerank-v3.5` through OpenRouter, reordering the top 100 fused results. The cookbook reranks the top k × 10 contextual vector results with Cohere `rerank-english-v3.0`. The README states this deviation.

### Models

Every model call goes through OpenRouter. The key is `OPENROUTER_API_KEY` in `.env`, which is gitignored. A model change is a config change. Nothing runs locally.

- Main embedding model: `mongodb/voyage-4`, for all six rows. The cookbook uses Voyage (`voyage-2`, which OpenRouter does not serve). Voyage is a MongoDB company, but only its embedding API is used. The vectors are stored and searched in Postgres.
- Embedding sweep, rows 1 to 4: `mongodb/voyage-4` and `baai/bge-base-en-v1.5`. `bge-base` is a small open model. It tests the post's claim that Voyage embeds better than cheaper models, and it shows whether the hybrid and contextual gains shrink as embeddings get stronger. Rows 3 and 4 reuse the embeddings of rows 1 and 2, so they add no embedding cost.
- Context writer: `anthropic/claude-haiku-5.5` with prompt caching.
- Reranker: `cohere/rerank-v3.5`.

### Metrics

- Pass@5, Pass@10 and Pass@20, computed as the cookbook's `evaluate_retrieval` does: per query, the share of its golden chunks found in the top k, averaged over queries. A unit test checks the implementation against a port of `evaluate_retrieval` on a fixture.
- Bootstrap 95% confidence intervals over queries for every Pass@k number.
- Compare the gain of each step with the cookbook's gain for the same step. Absolute scores differ, because the embedding model and the keyword engine differ.
- Latency: p50 of the SQL query per technique, at least 3 repeats. Rerank latency is timed once, on 50 queries, and includes the network round trip.
- Cost: one-off indexing cost (contexts, embeddings) and per-query cost (rerank), in dollars, from the token and search counts the API returns.

### Files and reproducibility

- `data/codebase/`: the downloaded dataset. Gitignored.
- `cache/llm/`: LLM-written contexts as JSONL, with model name, run date and token counts. Committed.
- `cache/rerank/`: rerank results as JSONL, with model name and run date. Committed.
- `cache/embeddings/`: embeddings, keyed by model and input. Gitignored. Rebuilding them costs well under $1.
- `results/<run_id>/`: one per-query CSV per run, plus that run's `env.json` (hardware, OS, image digest). Committed. `run_id` is the UTC start time.
- Hosted models cannot be pinned. Record the run date.

### Budget

The OpenRouter balance is about $1.97. Estimates from OpenRouter list prices on 2026-11-22, not measured spend:

- Contexts with Claude Haiku 5.5: about $0.20, from the cookbook's recorded token counts.
- All embeddings for two models: under $0.05.
- One rerank pass over rows 5 and 6: 496 searches at $0.001, about $0.50, if reranking 100 documents counts as one search.
- The rerank latency sample: 50 queries × 2 rows, about $0.10.

## Why

- A replication with one change per step shows experiment design and lets the gains sit next to published numbers.
- One dataset with published Pass@k keeps every row comparable and halves the loader, metric and analysis work.
- One database. A second engine (such as MongoDB) turns the project into a database contest.
- Postgres full-text search instead of true BM25, because the question is what the Postgres a team already runs can do. The gap to the cookbook's BM25 is stated, not closed.
- OpenRouter serves every model the ladder needs, including Cohere's reranker, so the project needs one key and no local model runtime.

## Not doing

- A second database, true BM25, or a vector index.
- Local models and any local model runtime.
- Answer generation and end-to-end answer accuracy. Retrieval only.
- LlamaIndex or another RAG framework. A framework would hide the SQL, which is what this project measures.
- Sweeping fusion weights, candidate counts, chunk sizes or rerankers.

## Stretch goals

Only after rows 1 to 6 have results:

- A document summary index (an LLM summary per document, retrieve documents by summary, return their chunks).
- BEIR SciFact as a second domain for rows 1, 3 and 5, scored with nDCG@10 against qrels.
