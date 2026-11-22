# Glossary

Terms as used in this repo. If code, issues or the README use a word differently, fix the word.

- **Corpus**: the documents of one BEIR dataset, stored as rows in one Postgres table.
- **Query**: a question from the dataset's test query set.
- **Qrels**: the dataset's relevance labels, mapping each query to its relevant documents.
- **Method**: one way to retrieve: keyword, vector, hybrid or hybrid + rerank.
- **Keyword**: Postgres built-in full-text search with `tsvector`, a GIN index and `ts_rank_cd`. Not true BM25.
- **BM25**: the standard keyword ranking function. Not run here; quoted from the BEIR paper as a reference.
- **Vector**: approximate nearest-neighbour search with a pgvector HNSW index.
- **Hybrid**: keyword and vector result lists merged by reciprocal rank fusion.
- **Rerank**: a cross-encoder scores each (query, document) pair from the top 100 hybrid results and reorders them. Runs in Python, outside Postgres.
- **RRF (reciprocal rank fusion)**: score = sum over lists of 1 / (k + rank). k = 60.
- **nDCG@10**: ranking quality of the top 10 against qrels, 1.0 is perfect.
- **recall@20**: share of a query's relevant documents found in the top 20. Anthropic reports 1 − recall@20 as the failure rate.
- **HNSW**: the graph index pgvector uses. Knobs: `m` (degree), `ef_construction` (build quality), `ef_search` (query effort).
