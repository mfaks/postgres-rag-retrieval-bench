# Glossary

Terms as used in this repo. Source: `agent-memory-benchmark-guide.pdf`. If code, issues or the README use a word differently, fix the word.

## Domain

- **Memory**: one stored item an agent writes (observation, tool result or summary): `id`, `session_id`, `kind`, `created_at`, `embedding`.
- **Session**: one agent's tenant scope. Every memory has a `session_id` and every search filters by it. Sizes are skewed: a few **heavy** sessions, many **light** ones.
- **Backend**: a memory store behind the common `Backend` protocol (`setup`, `bulk_load`, `write`, `search`, `close`). Two exist: **pgvector** and **Mongo**.
- **Adapter**: the code implementing `Backend` for one database. Everything above adapters is backend-agnostic.
- **Memory service**: the FastAPI layer over adapters (`POST /memories`, `POST /memories/search`) with pooling and backpressure.
- **MCP server**: the FastMCP layer over the same adapters, exposing `write_memory` and `search_memory`. Tools reference vectors by index so calls stay small.
- **Entry path**: how a client reaches a backend: **direct** (adapter call), **service** (HTTP) or **MCP**.

## Data

- **Base set**: vectors preloaded before a run.
- **Held-out set**: vectors agents write during a run, as new memories.
- **Query set**: vectors used for searches. The base, held-out and query sets are disjoint.
- **Ground truth**: exact top-k per (session, query) by brute force.
- **recall@k**: |returned ∩ ground truth| / |ground truth|. k = 10 unless stated.
- **Matched recall**: the parameter setting at which both engines reach the same recall target (e.g. 0.95). Every later experiment uses it.

## Workload

- **Simulated agent**: a scripted asyncio task looping write, search, think. No LLM in any measured run.
- **Closed loop**: each agent waits for a response before its next request, so load drops when the DB slows.
- **Open loop**: requests are issued at a fixed arrival rate. Latency is measured from the **scheduled** send time.
- **Coordinated omission**: the bias closed loop adds, under-sampling slow periods. Every chart states its loop mode.
- **Write ratio**: fraction of steps that are writes (0.2, 0.5, 0.8).
- **Run**: one named config in `config/experiments.yaml` at one point (agent count, ratio, repetition), producing one Parquet of raw per-op latencies. Never aggregate before analysis.
- **Warm-up**: the first minute of a run, discarded.
- **Reset**: restoring the store to the base state before each run. pgvector: delete written rows, then `VACUUM` (or reindex if the index is bloated). Mongo: delete written rows, then wait for **mongot** to catch up. Both end with a row-count check.

## Freshness

- **Probe**: write a memory, then poll search until its id appears in the top 10.
- **Lag**: time from write acknowledgement to the id first appearing in search results. Resolution is limited by the poll interval.
- **Timeout rate**: share of probes where the id never appeared within the timeout.
- **Read-your-writes**: a search sees the same session's earlier acknowledged writes. pgvector gives it by default. Mongo needs the service-level fix below.
- **Read-your-writes mode**: optional service feature. A short per-session buffer of recent writes is merged into Mongo search results.

## Database terms

- **HNSW**: the approximate nearest-neighbour graph index both engines use. Knobs: `m` (degree), `ef_construction` (build quality), `ef_search` (pg) / `numCandidates` (Mongo) (query effort).
- **mongot**: MongoDB's separate search process. It follows change streams, so vector search is eventually consistent.
- **Post-filter vs pre-filter**: pgvector applies `WHERE session_id` after the index scan, which can return fewer than k rows. Mongo `$vectorSearch` pre-filters on fields indexed as `filter`.
- **Iterative scan**: pgvector 0.8+ option (`hnsw.iterative_scan`) that keeps scanning until k rows pass the filter.
- **Backpressure**: the service caps in-flight requests with a semaphore and sheds load (HTTP 503) rather than queueing.

## Experiments

| ID | Name | Priority |
|----|------|----------|
| E1 | Unfiltered recall/latency frontier | Baseline |
| E2 | Filtered (per-session) recall/latency | Must |
| E3 | Mixed read/write under concurrency | Must |
| E4 | Read-after-write freshness (headline) | Headline |
| E5 | Cost of each layer (direct, service, MCP) | Should |
| E6 | Ingest and index build | Nice |

## Rules, not terms (never cut)

Matched recall, E4 freshness, the Limitations section.
