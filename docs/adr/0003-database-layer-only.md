# 0003. Benchmark the database layer only, in Python

Status: accepted

## Decision

The load generator calls the backend adapters directly. The build guide's layers above the adapters are out of scope: the FastAPI memory service, the MCP server, E5 (cost of each layer), the read-your-writes service mode, the real-agent MCP demo, and the phase-two Go port. E6 (ingest and index build) is cut too. Open-loop mode stays.

## Why

- The question is pgvector versus MongoDB. Every cut item measures something else: HTTP, MCP or Go overhead, or setup cost.
- The agent-memory part is the workload, not the transport: per-session writes, each followed shortly by a filtered search of that session's own recent writes. Direct calls keep that intact.
- A small scope that is measured well beats a wide one: matched recall, E4 freshness and the Limitations section get the time.
- The guide's case for Go is "Python may be the bottleneck". The methodology already covers that: track client CPU, scale out processes, and say so when it applies.

## Consequences

- The README states that real agents would reach memory through a service or MCP layer, and that its overhead is not measured.
- Mongo's read-your-writes gap is reported from E4. Fixes above the database (a per-session buffer, waiting for the index) are discussed, not built.
- If client CPU shows Python limits a result, the README says so under Limitations.
- `fastapi`, `uvicorn` and `mcp` are not dependencies. Reopen as new issues if the results make a layer worth measuring.
