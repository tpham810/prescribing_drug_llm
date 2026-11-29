"""Build the persistent ChromaDB index from parsed FDA label chunks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import chromadb
from sentence_transformers import SentenceTransformer

from prescribing_drug_llm.chunk import (
    DEFAULT_CHUNKS_PATH,
    DEFAULT_CSV,
    DEFAULT_RAW_DIR,
    Chunk,
    build_all_chunks,
)

DEFAULT_CHROMA_DIR = Path("data/index/chroma")
COLLECTION_NAME = "labels"
EMBED_MODEL_NAME = "BAAI/bge-base-en-v1.5"


def get_embedder(model_name: str = EMBED_MODEL_NAME) -> SentenceTransformer:
    """Load the local BGE embedding model, preferring the local cache."""
    try:
        return SentenceTransformer(model_name, local_files_only=True)
    except Exception:
        return SentenceTransformer(model_name)


def index_chunks(
    chunks: list[Chunk],
    client: Any,
    embedder: Any,
    collection_name: str = COLLECTION_NAME,
    batch_size: int = 64,
) -> int:
    """Recreate the Chroma collection and insert all chunks with explicit embeddings."""
    try:
        client.delete_collection(name=collection_name)
    except Exception:
        pass

    collection = client.create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        texts = [c.text for c in batch]
        vectors = embedder.encode(texts, normalize_embeddings=True)
        embeddings = [v.tolist() if hasattr(v, "tolist") else list(v) for v in vectors]
        metadatas = [
            {
                "chunk_id": c.chunk_id,
                "drug_id": c.drug_id,
                "section_number": c.section_number,
                "section_title": c.section_title,
                "page_start": c.page_start,
                "page_end": c.page_end,
                "is_table": c.is_table,
                "label_revision_date": c.label_revision_date,
            }
            for c in batch
        ]
        collection.add(
            ids=[c.chunk_id for c in batch],
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )

    return len(chunks)


def build_index(
    csv_path: Path = DEFAULT_CSV,
    raw_dir: Path = DEFAULT_RAW_DIR,
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    client: Any = None,
    embedder: Any = None,
) -> int:
    """Run parse -> chunk -> embed and recreate the Chroma labels collection."""
    chunks = build_all_chunks(csv_path=csv_path, raw_dir=raw_dir, out_path=chunks_path)
    if client is None:
        chroma_dir.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(chroma_dir))
    if embedder is None:
        embedder = get_embedder()
    return index_chunks(chunks=chunks, client=client, embedder=embedder)


def main() -> int:
    """CLI entry point for building the ChromaDB index."""
    count = build_index()
    print(f"Indexed {count} chunks into {DEFAULT_CHROMA_DIR} (collection={COLLECTION_NAME})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
