# 0002. Add a reranking step after hybrid search

Status: accepted

## Decision

Add a fourth method: hybrid search followed by a local cross-encoder reranker. This reverses the "Rerankers" item in ADR 0001's "Not doing" list.

- Reranker: `BAAI/bge-reranker-base` from sentence-transformers, run locally, so a rerun still needs no API key. Pin the model revision and record it.
- Input: the top 100 hybrid results per query. The reranker reorders them and the method returns the new order.
- Latency is reported per query as the hybrid SQL plus the reranking step. Reranking runs in Python, outside Postgres. Record the device (CPU or GPU/MPS) in `results/env.json`.

## Why

- Anthropic's Contextual Retrieval post reports that reranking is better than no reranking and that the gain stacks with hybrid search. This project can measure that gain on plain hybrid search, without contextual chunks.
- The useful finding is the trade-off: how much nDCG@10 and recall@20 the reranker adds, and how much latency it costs per query.

## Not doing

- Hosted rerankers (Cohere, Voyage): they need an API key.
- Sweeping the number of results reranked, or comparing reranker models.
- Reranking keyword-only or vector-only results.

## Consequences

- The README and `docs/methodology.md` list four methods, not three.
- Reranking cannot reach documents that hybrid search does not return in its top 100. The README states this.
