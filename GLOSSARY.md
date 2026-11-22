# Glossary

Terms as used in this repo. If code, issues or the README use a word differently, fix the word.

- **Corpus**: the chunks of one dataset, stored as rows in one Postgres table.
- **Chunk**: one indexed unit of text. In SciFact a chunk is a whole abstract.
- **Document**: the source a chunk came from (a code file, an abstract). Contextual chunks and summaries are written from the whole document.
- **Query**: a question from the dataset's evaluation set.
- **Golden chunk**: a chunk the codebase dataset marks as correct for a query. Most queries have one, some have up to 7.
- **Qrels**: SciFact's relevance labels, mapping each query to its relevant documents.
- **Technique**: one step of the ladder: vector, contextual vector, hybrid, contextual hybrid, hybrid + rerank, contextual hybrid + rerank, or (optional) summary index.
- **Ladder**: the techniques in order, each adding one change to the one before.
- **Contextual chunk**: a chunk with a short LLM-written context prepended, explaining where it sits in its document. Embedded and keyword-indexed as one text.
- **Summary index**: one LLM-written summary per document. Retrieval matches the query against summaries and returns the matching documents' chunks.
- **Keyword**: Postgres built-in full-text search with `websearch_to_tsquery`, `tsvector`, a GIN index and `ts_rank_cd`. Not true BM25.
- **BM25**: the standard keyword ranking function. Not run here. The cookbook uses it via Elasticsearch, and BEIR publishes BM25 numbers for SciFact.
- **Vector**: approximate nearest-neighbour search with a pgvector HNSW index.
- **Hybrid**: keyword and vector result lists merged by weighted rank fusion.
- **Rank fusion**: the cookbook's formula. score = 0.8 / vector rank + 0.2 / keyword rank, ranks starting at 1, over 150 candidates from each list. Not RRF with k = 60.
- **Rerank**: a cross-encoder scores each (query, chunk) pair from the top 100 hybrid results and reorders them. Runs in Python, outside Postgres.
- **Pass@k**: per query, the share of its golden chunks found in the top k, averaged over queries. The cookbook's metric.
- **nDCG@10**: ranking quality of the top 10 against qrels, 1.0 is perfect.
- **recall@20**: share of a query's relevant documents found in the top 20. Anthropic reports 1 − recall@20 as the failure rate.
- **HNSW**: the graph index pgvector uses. Knobs: `m` (degree), `ef_construction` (build quality), `ef_search` (query effort, and the maximum rows a query returns).
