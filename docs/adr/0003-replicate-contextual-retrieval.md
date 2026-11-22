# 0003. Replicate Contextual Retrieval in stock Postgres

Status: accepted

This is the only ADR in force. It defines the project's scope. ADRs 0001 and 0002 were superseded and deleted. New ADRs start at 0004.

## Decision

The project replicates the technique ladder from Anthropic's Contextual Retrieval post and cookbook in one stock Postgres. It measures what each technique adds in retrieval quality, query latency and dollar cost.

Question: in the Postgres a team already runs, how much does each Contextual Retrieval technique add, and what does it cost?

### Database

- One database: the `pgvector/pgvector` image (tag pinned in `docker-compose.yml`), with no other extensions. Code reads the connection string from `DATABASE_URL`, default `postgresql://bench:bench@localhost:5432/bench`.
- Keyword search: Postgres full-text search with `websearch_to_tsquery`, a GIN index and `ts_rank_cd`. This is not BM25. The cookbook uses Elasticsearch BM25, so keyword and hybrid numbers are not a like-for-like match.
- Vector search: pgvector HNSW, cosine distance on L2-normalized vectors. Fixed settings: `m = 16`, `ef_construction = 64`, `ef_search = 200`. `ef_search` must be at least the 150 candidates that fusion needs, because HNSW returns at most `ef_search` rows.

### Data

- Primary: the cookbook's codebase dataset (MIT license), from `anthropics/claude-cookbooks` at commit `8ad5de647d4f0f50c95d74aabc8aa20a3f70cdd3`, folder `capabilities/contextual-embeddings/data/`. It has 90 files from 9 repositories, split into 737 chunks, and 248 queries. Each query lists its golden chunks: 220 queries have one, 28 have 2 to 7.
- Secondary: BEIR SciFact (about 5k abstracts, 300 test queries, test split only), for the techniques that need no document context (rows 1, 3 and 5 below).
- No FiQA. Its documents are about one chunk each, so it cannot test contextual techniques, and it costs about 10× more to embed than SciFact.

### Technique ladder

Each row adds one change, so the gain of each step can be read off directly.

| # | Technique | Codebase | SciFact |
|---|---|---|---|
| 1 | Vector (pgvector HNSW) | yes | yes |
| 2 | Contextual vector: an LLM-written context is prepended to each chunk before embedding | yes | no |
| 3 | Hybrid: vector + full-text search, weighted rank fusion | yes | yes |
| 4 | Contextual hybrid: rows 2 and 3 combined, full-text search also indexes the context | yes | no |
| 5 | Hybrid + rerank | yes | yes |
| 6 | Contextual hybrid + rerank: the full pipeline | yes | no |
| 7 | Optional: document summary index (an LLM summary per document, retrieve documents by summary, return their chunks) | yes | no |

- Fusion copies the cookbook's `retrieve_advanced`: 150 candidates from each retriever, score = 0.8 / vector rank + 0.2 / keyword rank, ranks starting at 1, in one SQL query. There is no k = 60 constant.
- Reranker: local cross-encoder `BAAI/bge-reranker-base` (revision pinned), reordering the top 100 fused results. It runs in Python, outside Postgres. The cookbook instead reranks the top k × 10 contextual vector results with Cohere `rerank-english-v3.0`. The README states this deviation.

### Models

- Every hosted model call goes through OpenRouter. The key is `OPENROUTER_API_KEY` in `.env`, which is gitignored. A model change is a config change.
- Main embedding model: `mongodb/voyage-4`. The cookbook uses Voyage (`voyage-2`, which OpenRouter does not serve).
- Model sweep, rows 1 and 2 only on the codebase dataset: local `BAAI/bge-small-en-v1.5` (no key), `mongodb/voyage-4`, and `google/gemini-embedding-001`. This tests the post's claim that Voyage and Gemini embed best.
- Context and summary writer: `anthropic/claude-haiku-5.5` with prompt caching.

### Metrics

- Codebase: Pass@5, Pass@10 and Pass@20, computed as the cookbook's `evaluate_retrieval` does: per query, the share of its golden chunks found in the top k, averaged over queries.
- SciFact: nDCG@10 and recall@20 against qrels.
- Bootstrap 95% confidence intervals over queries for every quality number.
- Latency: p50 per technique, at least 3 timing repeats. Rerank latency includes the hybrid query.
- Cost: one-off indexing cost (LLM context, summaries, embeddings) and per-query cost, in dollars, from the token counts the APIs return.

### Files and reproducibility

- `data/<dataset>/`: downloaded datasets. Gitignored.
- `cache/llm/`: every LLM output (contexts, summaries) as JSONL, with model name, run date and token counts. Committed, because it is small and is the part that is expensive and not deterministic.
- `cache/embeddings/`: embeddings, keyed by model and input. Gitignored. Rebuilding them needs a key and costs well under $1. The local `bge-small-en-v1.5` row needs no key.
- `results/<run_id>/`: one per-query CSV per run, plus that run's `env.json` (hardware, OS, image digest). Committed. `run_id` is the UTC start time.
- Hosted models cannot be pinned. Record the run date. Same machine and pinned image for every technique.

### Budget

The OpenRouter balance is about $1.97. Estimate from OpenRouter list prices on 2026-11-22 and the cookbook's recorded token counts: contextualizing the codebase dataset with Claude Haiku 5.5 costs about $0.20. All embeddings for both datasets and three models cost under $1. These are estimates, not measured spend.

## Why

- A replication with one change per step shows experiment design and lets the results sit next to published numbers.
- Contextual techniques need documents with several chunks. BEIR documents are mostly single chunks, so the codebase dataset is the primary one.
- One database. A second engine (such as MongoDB) turns the project into a database contest, and making two engines' latency fair costs more than the question.
- Postgres full-text search instead of true BM25, because the question is what the Postgres a team already runs can do. The gap to the cookbook's BM25 is stated, not closed.
- OpenRouter serves Voyage, Gemini and Claude Haiku, so one key covers every hosted model.

## Not doing

- MongoDB or any second database.
- True BM25 (ParadeDB, Elasticsearch, or BM25 in Python).
- Answer generation and end-to-end answer accuracy. Retrieval only.
- LlamaIndex or another RAG framework. The summary index is a few SQL queries and LLM calls. A framework would hide the SQL, which is what this project measures.
- Hosted rerankers. Sweeping fusion weights, candidate counts, chunk sizes, HNSW settings or rerankers.
- FiQA and a third dataset.
