.PHONY: up load bench plots test lint

# Returns once containers are healthy, not once a search index is queryable; only the smoke test waits for that.
up:
	docker compose up -d --wait
	uv run python -m bench.env

load:
	uv run python -m bench.data

bench:
	uv run python -m bench.run

plots:
	uv run python -m analysis.plots

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest
