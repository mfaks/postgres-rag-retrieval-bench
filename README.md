# postgres-rag-retrieval-bench

A replication of Anthropic's Contextual Retrieval in the Postgres a team already runs. How much does each technique add in retrieval quality, and what does it cost in latency and dollars?

Status: in progress. No results yet.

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

Details are in [`docs/methodology.md`](docs/methodology.md). The scope decision is in [`docs/adr/0003-replicate-contextual-retrieval.md`](docs/adr/0003-replicate-contextual-retrieval.md).

## Run

```sh
make hooks  # once per clone: run lint and tests before every push
make up     # start Postgres with pgvector and record the environment
make test   # unit tests and a database smoke test
```

## Limitations

- Keyword search uses `ts_rank_cd`, not BM25, so keyword and hybrid scores are not a like-for-like match with the cookbook.
- The reranker is `rerank-v3.5` over fused results. The cookbook uses `rerank-english-v3.0` over contextual vector results.
- The cookbook embeds with `voyage-2`, which OpenRouter does not serve. This project uses `voyage-4`, so absolute scores differ. Step gains are the comparable numbers.
- Reranking only reorders the top 100 hybrid results, so it cannot recover chunks hybrid search missed.
- Hosted models cannot be pinned. Results are tied to the run date.
- One dataset of 737 chunks. Results describe this scale and domain only.
- Docker Desktop on macOS adds a VM layer to SQL latency. Rerank latency is mostly network.
