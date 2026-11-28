"""Download and load the Claude cookbook codebase dataset."""

import json
from dataclasses import dataclass
from pathlib import Path

import httpx

COMMIT = "8ad5de647d4f0f50c95d74aabc8aa20a3f70cdd3"
BASE_URL = (
    f"https://raw.githubusercontent.com/anthropics/claude-cookbooks/{COMMIT}"
    "/capabilities/contextual-embeddings/data"
)
CHUNKS_FILE = "codebase_chunks.json"
EVAL_FILE = "evaluation_set.jsonl"
DEFAULT_DATA_DIR = Path("data/codebase")

ChunkKey = tuple[str, int]


@dataclass(frozen=True)
class Document:
    doc_id: str
    original_uuid: str
    content: str


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    original_uuid: str
    original_index: int
    content: str

    @property
    def key(self) -> ChunkKey:
        return (self.original_uuid, self.original_index)


@dataclass(frozen=True)
class Query:
    query_id: int
    text: str
    golden_chunks: tuple[ChunkKey, ...]


def download_dataset(data_dir: Path = DEFAULT_DATA_DIR) -> tuple[Path, Path]:
    """Download the pinned codebase chunks and evaluation set if missing."""
    data_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for filename in (CHUNKS_FILE, EVAL_FILE):
        dest = data_dir / filename
        if not dest.exists():
            response = httpx.get(f"{BASE_URL}/{filename}", follow_redirects=True, timeout=30.0)
            response.raise_for_status()
            dest.write_bytes(response.content)
        paths.append(dest)
    return paths[0], paths[1]


def load_corpus(path: Path = DEFAULT_DATA_DIR / CHUNKS_FILE) -> tuple[list[Document], list[Chunk]]:
    """Load documents and chunks from `codebase_chunks.json`."""
    raw_docs = json.loads(path.read_text(encoding="utf-8"))
    documents: list[Document] = []
    chunks: list[Chunk] = []
    for doc in raw_docs:
        documents.append(
            Document(
                doc_id=doc["doc_id"],
                original_uuid=doc["original_uuid"],
                content=doc["content"],
            )
        )
        for chunk in doc["chunks"]:
            chunks.append(
                Chunk(
                    chunk_id=chunk["chunk_id"],
                    doc_id=doc["doc_id"],
                    original_uuid=doc["original_uuid"],
                    original_index=chunk["original_index"],
                    content=chunk["content"],
                )
            )
    return documents, chunks


def load_queries(path: Path = DEFAULT_DATA_DIR / EVAL_FILE) -> list[Query]:
    """Load evaluation queries and their golden chunk keys from `evaluation_set.jsonl`."""
    queries: list[Query] = []
    for query_id, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        row = json.loads(line)
        golden = tuple((doc_uuid, int(idx)) for doc_uuid, idx in row["golden_chunk_uuids"])
        queries.append(Query(query_id=query_id, text=row["query"], golden_chunks=golden))
    return queries


if __name__ == "__main__":
    chunks_path, eval_path = download_dataset()
    print(f"Downloaded dataset to {chunks_path} and {eval_path}")
