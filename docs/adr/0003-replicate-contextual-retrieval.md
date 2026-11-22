# 0003. Replicate Contextual Retrieval in stock Postgres

Status: accepted

This is the only ADR in force. It defines the project's scope.

## Decision

The project replicates the technique ladder from Anthropic's Contextual Retrieval post and cookbook in one stock Postgres. It measures what each technique adds in retrieval quality, query latency and dollar cost.

Question: in the Postgres a team already runs, how much does each Contextual Retrieval technique add, and what does it cost?

### Database

- One database: the `pgvector/pgvector` image (tag pinned in `docker-compose.yml`), with no other extensions.
- Keyword search: Postgres full-text search with `websearch_to_tsquery`, a GIN index and `ts_rank_cd`. This is not BM25. See open question 1.
- Vector search: pgvector HNSW, cosine distance on L2-normalized vectors. Fixed settings: `m = 16`, `ef_construction = 64`, `ef_search = 200`. `ef_search` must be at least the 150 candidates that fusion needs, because HNSW returns at most `ef_search` rows.

### Data

- Primary: the cookbook's codebase dataset, 737 chunks from 9 codebases and 248 queries, each with a golden chunk. Documents have several chunks, so contextual chunks and summaries have something to add. Published Pass@k numbers exist for each stage.
- Secondary: BEIR SciFact (about 5k abstracts, 300 test queries, test split only), for the techniques that need no document context (rows 1, 3 and 5 below).
- No FiQA. Its documents are about one chunk each, so it cannot test contextual techniques, and it costs about 10× more to embed than SciFact.

### Technique ladder

Each row adds one change, so the gain of each step can be read off directly.

| # | Technique | Codebase | SciFact |
|---|---|---|---|
| 1 | Vector (pgvector HNSW) | yes | yes |
| 2 | Contextual vector: an LLM-written context is prepended to each chunk before embedding | yes | no |
| 3 | Hybrid: vector + full-text search, weighted RRF | yes | yes |
| 4 | Contextual hybrid: rows 2 and 3 combined, full-text search also indexes the context | yes | no |
| 5 | Hybrid + rerank | yes | yes |
| 6 | Contextual hybrid + rerank: the full pipeline | yes | no |
| 7 | Optional: document summary index (an LLM summary per document, retrieve documents by summary, return their chunks) | yes | no |

- Fusion follows the cookbook: 150 candidates from each retriever, reciprocal rank fusion with k = 60, weighted 0.8 vector and 0.2 keyword, in one SQL query.
- Reranker: local cross-encoder `BAAI/bge-reranker-base` (revision pinned), reordering the top 100 fused results. It runs in Python, outside Postgres. The cookbook uses Cohere `rerank-english-v3.0`. The README states this deviation.

### Models

- Model calls go through OpenRouter (`OPENROUTER_API_KEY` in `.env`, never committed), so a model change is a config change. Voyage models go through Voyage's own API if OpenRouter does not serve them.
- Main embedding model: one hosted model, chosen once and used for the whole ladder.
- Model sweep, rows 1 and 2 only on the codebase dataset: local `BAAI/bge-small-en-v1.5` (no key), one Voyage model, and one more hosted model (Gemini or Qwen3-Embedding-8B). This tests the post's claim that Voyage and Gemini embed best.
- Context and summary writer: Claude Haiku with prompt caching. A cheaper model is allowed if the budget needs it. Record the model and its cost.

### Metrics

- Codebase: Pass@5, Pass@10 and Pass@20 (the golden chunk is in the top k), as in the cookbook.
- SciFact: nDCG@10 and recall@20 against qrels.
- Bootstrap 95% confidence intervals over queries for every quality number.
- Latency: p50 per technique, at least 3 timing repeats. Rerank latency includes the hybrid query.
- Cost: one-off indexing cost (LLM context, summaries, embeddings) and per-query cost, in dollars, from the token counts the APIs return.

### Reproducibility

- Every LLM output and embedding is cached to disk with its model name, version or date, and token counts. The eval reruns from the cache with no API key. Only rebuilding the cache needs a key and money.
- Hosted models cannot be pinned. Record the run date.
- Same machine and pinned image for every technique. Record hardware in `results/env.json` per run.

## Why

- A replication with one change per step shows experiment design and lets the results sit next to published numbers.
- Contextual techniques need documents with several chunks. BEIR documents are mostly single chunks, so the codebase dataset is the primary one.
- One database. A second engine (such as MongoDB) turns the project into a database contest, and making two engines' latency fair costs more than the question. The one real advantage of MongoDB Atlas Search, true BM25, is covered by open question 1.
- OpenRouter makes model swaps cheap, which the model sweep needs.

## Not doing

- MongoDB or any second database.
- Answer generation and end-to-end answer accuracy. Retrieval only.
- LlamaIndex or another RAG framework. The summary index is a few SQL queries and LLM calls. A framework would hide the SQL, which is what this project measures.
- Hosted rerankers. Sweeping fusion weights, candidate counts, chunk sizes, HNSW settings or rerankers.
- FiQA and a third dataset.

## Open questions

1. True BM25: keep `ts_rank_cd` only, or add a true BM25 row computed in Python, closer to the cookbook's Elasticsearch BM25?
2. Budget: contextualizing the codebase dataset cost about $2.85 with prompt caching in the cookbook (earlier Haiku model). Top up OpenRouter credit, or use a cheaper context writer?
3. The codebase dataset's license: confirm results and derived contexts can be published.
4. Which hosted model is the main embedding model.
