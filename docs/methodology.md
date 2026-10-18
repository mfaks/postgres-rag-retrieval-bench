# Methodology and architecture

Source: the build guide, kept locally as `spec.pdf` (gitignored, so it is absent from fresh clones and worktrees). This file holds what agents need from it. Read it before choosing infrastructure or designing an experiment. Terms are defined in `GLOSSARY.md`.

## Question

Which database holds up better as agent memory under concurrent load, and how fresh is what an agent reads back? pgvector (HNSW updated in the inserting transaction, strongly consistent) versus MongoDB Vector Search (index kept by a separate `mongot` process following change streams, eventually consistent).

Everything in the guide is a hypothesis. Reports state what was measured, including results that contradict expectations.

## Architecture

- Load generator (Python, asyncio) calls the backends directly, through the HTTP service, or through MCP. Comparing the three paths isolates the cost of each layer (E5).
- Memory service (FastAPI): `POST /memories`, `POST /memories/search`, connection pooling, semaphore backpressure that sheds load with 503.
- MCP server (FastMCP, streamable HTTP): `write_memory`, `search_memory`. Tools reference vectors by index.
- Backend adapters behind one `Backend` protocol (setup, bulk_load, write, search, close). pgvector and Mongo each implement it. Everything above this layer is backend-agnostic.

## Fixed design decisions

| Decision | Choice | Why |
|---|---|---|
| Embeddings | Precomputed public dataset; held-out vectors act as new memories | Keeps the embedding model out of the measured path |
| Agents | Scripted asyncio tasks, no LLM in any measured run | LLM latency and nondeterminism would swamp database numbers |
| Tenancy | Every memory has a `session_id`; every search filters by it | Realistic, and exercises filtered ANN search where the engines differ most |
| Deployment | Both databases in Docker Compose on one machine, identical resource budget per system | Reproducible and fair. Single-node limitation is documented, not hidden |
| Language | Python 3.12 in v1; Go service (`service-go/`) in v2 | Fastest path to correct numbers |
| Mongo driver | PyMongo `AsyncMongoClient`, not Motor | Motor is deprecated |

## Data

From the build guide's Phase 1.

- Use a public precomputed embedding dataset, 100k to 500k vectors, so load and index build take minutes, not hours.
- L2-normalize the vectors and use cosine or inner-product similarity in both databases.
- Split into three disjoint sets: base (preloaded), held-out (written during runs) and queries.
- Assign every base and held-out vector a `session_id` (for example 1,000 sessions) with a skewed distribution: a few heavy sessions, many light ones.
- Compute exact top-k (k = 10) per (session, query) by brute force over that session's vectors.

## Experiments

| ID | Question | Vary | Measure | Priority |
|---|---|---|---|---|
| E1 | Recall/latency frontier, unfiltered | `ef_search` / `numCandidates` | recall@10, p50/p99 | Baseline |
| E2 | Same, filtered by session | heavy vs light session; pgvector iterative scan on/off | recall@10, p50/p99, rows scanned | Must |
| E3 | Mixed read/write under concurrency | agents 1 to 128; write ratio 0.2/0.5/0.8 | p50/p99 per op type, throughput, errors, CPU | Must |
| E4 | Read-after-write freshness | background load 0/16/64 agents | lag distribution, timeout rate | Headline |
| E5 | Cost of each layer | direct / HTTP service / MCP | p50/p99 per path | Should |
| E6 | Ingest and index build (optional) | dataset size | load time, index build time, disk/memory | Nice |

If time is short, cut in this order: E6, open-loop mode, service read-your-writes mode, real-agent MCP demo.

Never cut: matched recall, E4 freshness, the Limitations section.

## Methodology rules

- **Compare at matched recall.** Pick a recall target (for example 0.95) and compare latency at the parameter setting where both engines reach it. Latency without recall is meaningless.
- **Tune both engines comparably.** Same HNSW graph degree and build effort where the knobs exist.
- **Warm up, then measure.** Discard the first minute. Report whether data fits in memory.
- **Same resources, pinned versions.** Identical total CPU/memory per system, exact image tags, hardware recorded in `results/env.json` at the start of every run.
- **At least 3 repeats per point.** Show the spread.
- **Prove the client isn't the bottleneck.** Track client CPU. If it nears 100%, scale out processes and say so.
- **Mind coordinated omission.** Closed-loop load hides tail latency. Include an open-loop run (fixed arrival rate, latency measured from the scheduled send time) and label every chart with its mode.
- **Report tails, not means.** Never average percentiles across runs: pool raw samples, or report the median of per-run p99 with the spread.
- **Publish raw data and configs.** Anyone should be able to rerun a chart. Every run is a named config in `config/experiments.yaml`, not CLI flags. Raw per-operation latencies go to Parquet and are never pre-aggregated.

## Experiment details that are easy to get wrong

- **Freshness probe (E4):** write, then poll search until the memory's id appears in the top 10 (membership, not rank 1; ANN may not return an exact self-match first). Poll interval limits resolution, so state it. Expectation (hypothesis): pgvector visible on the first poll, Mongo lagging as write rate rises. Report what is seen.
- **pgvector:** build the HNSW index after bulk load, since inserting into an existing graph is far slower. Watch `maintenance_work_mem`. Filtered queries need `hnsw.iterative_scan` (0.8+) or recall drops when the filter is selective.
- **Mongo:** the vector index builds asynchronously. Poll `list_search_indexes()` until queryable before benchmarking. Filter fields must be declared as `filter` in the index definition.
- **Service:** size the connection pool explicitly and record it. Each uvicorn worker has its own pool.

## Known limitations to carry into the README

- Single node: no replication, sharding, or dedicated search nodes. Results describe single-node behavior.
- Docker Desktop on macOS adds a VM layer. Note it when it applies.
- Simulated agents, not real LLM agents.
- Freshness resolution is bounded by the poll interval.
