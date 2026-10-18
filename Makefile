.PHONY: up load bench plots test lint

up:
	docker compose up -d --wait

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
