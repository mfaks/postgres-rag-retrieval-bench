.PHONY: up test lint hooks

up:
	docker compose up -d --wait
	uv run python -m bench.env

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest

hooks:
	git config core.hooksPath .githooks
