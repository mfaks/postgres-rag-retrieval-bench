import os
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import httpx
from dotenv import load_dotenv

BASE_URL = "https://openrouter.ai/api/v1"
CONTEXT_MODEL = "anthropic/claude-haiku-5.5"
MAIN_EMBED_MODEL = "mongodb/voyage-4"
SWEEP_EMBED_MODEL = "baai/bge-base-en-v1.5"
RERANK_MODEL = "cohere/rerank-v3.5"

CONTEXT_PROMPT = (
    "Here is the chunk we want to situate within the whole document\n"
    "<chunk>\n{chunk_content}\n</chunk>\n"
    "Please give a short succinct context to situate this chunk within the overall document "
    "for the purposes of improving search retrieval of the chunk. "
    "Answer only with the succinct context and nothing else."
)


def today_utc() -> str:
    """Return today's UTC date in ISO format (YYYY-MM-DD)."""
    return datetime.now(UTC).date().isoformat()


def _headers() -> dict[str, str]:
    load_dotenv()
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not set in the environment or .env")
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }


def _post(
    endpoint: str,
    payload: dict[str, Any],
    client: httpx.Client | None = None,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """POST JSON to an OpenRouter endpoint and return the parsed response body."""
    url = f"{BASE_URL}/{endpoint.lstrip('/')}"
    if client is not None:
        resp = client.post(url, json=payload, headers=_headers(), timeout=timeout)
    else:
        resp = httpx.post(url, json=payload, headers=_headers(), timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def write_context(
    doc_content: str,
    chunk_content: str,
    model: str = CONTEXT_MODEL,
    client: httpx.Client | None = None,
) -> tuple[str, dict[str, Any]]:
    """Generate a short situating context for one chunk using prompt cahcing on hte document."""
    payload = {
        "model": model,
        "temperature": 0.0,
        "max_tokens": 200,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": f"<document>\n{doc_content}\n</document>",
                        "cache_control": {"type": "ephemeral"},
                    },
                    {
                        "type": "text",
                        "text": CONTEXT_PROMPT.format(chunk_content=chunk_content),
                    },
                ],
            }
        ],
    }
    data = _post("chat/completions", payload, client=client)
    text = data["choices"][0]["message"]["content"].strip()
    return text, data.get("usage", {})


def embed_texts(
    texts: Sequence[str],
    model: str = MAIN_EMBED_MODEL,
    client: httpx.Client | None = None,
) -> tuple[list[list[float]], dict[str, Any]]:
    """Embed a batch of tests in input order"""
    if not texts:
        return [], {}
    payload = {"model": model, "input": list(texts)}
    data = _post("embeddings", payload, client=client)
    items = sorted(data["data"], key=lambda item: item["index"])
    vectors = [item["embedding"] for item in items]
    return vectors, data.get("usage", {})


def rerank(
    query_text: str,
    documents: Sequence[str],
    model: str = RERANK_MODEL,
    top_n: int | None = None,
    client: httpx.Client | None = None,
) -> tuple[list[tuple[int, float]], dict[str, Any]]:
    """Rerank candidate docuemtns and return (original_index, relevance_score) pairs"""
    if not documents:
        return [], {}
    payload: dict[str, Any] = {
        "model": model,
        "query": query_text,
        "documents": list(documents),
    }
    if top_n is not None:
        payload["top_n"] = top_n
    data = _post("rerank", payload, client=client)
    results = sorted(
        data["results"],
        key=lambda item: float(item["relevance_score"]),
        reverse=True,
    )
    ranked = [(int(item["index"]), float(item["relevance_score"])) for item in results]
    return ranked, data.get("usage", data.get("meta", {}))
