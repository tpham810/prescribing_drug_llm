"""Drug dictionary matching and ChromaDB dense retrieval."""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

import chromadb

from prescribing_drug_llm.build_index import (
    COLLECTION_NAME,
    DEFAULT_CHROMA_DIR,
    get_embedder,
)
from prescribing_drug_llm.chunk import DEFAULT_CSV, Chunk

_BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def load_drug_aliases(csv_path: Path = DEFAULT_CSV) -> list[tuple[str, list[str]]]:
    """Load (drug_id, aliases) pairs from drugs.csv."""
    entries: list[tuple[str, list[str]]] = []
    with csv_path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            drug_id = row["drug_id"].strip()
            aliases: list[str] = []
            for col in ("generic", "brands"):
                for part in row.get(col, "").split("|"):
                    cleaned = part.strip().lower()
                    if cleaned and cleaned not in aliases:
                        aliases.append(cleaned)
            # Match longer aliases first (e.g. "metoprolol succinate" before "metoprolol")
            aliases.sort(key=len, reverse=True)
            entries.append((drug_id, aliases))
    return entries


def match_drugs(
    question: str,
    drug_aliases: list[tuple[str, list[str]]] | None = None,
    csv_path: Path = DEFAULT_CSV,
) -> list[str]:
    """Return matched drug_ids using case-insensitive whole-word matching."""
    if drug_aliases is None:
        drug_aliases = load_drug_aliases(csv_path)

    matched: list[str] = []
    for drug_id, aliases in drug_aliases:
        for alias in aliases:
            pattern = re.compile(rf"(?<!\w){re.escape(alias)}(?!\w)", re.IGNORECASE)
            if pattern.search(question):
                matched.append(drug_id)
                break
    return matched


def _meta_to_chunk(meta: dict[str, Any], text: str) -> Chunk:
    """Reconstruct a Chunk model from Chroma metadata and document text."""
    return Chunk(
        chunk_id=str(meta["chunk_id"]),
        drug_id=str(meta["drug_id"]),
        section_number=str(meta["section_number"]),
        section_title=str(meta["section_title"]),
        page_start=int(meta["page_start"]),
        page_end=int(meta["page_end"]),
        is_table=bool(meta["is_table"]),
        label_revision_date=str(meta["label_revision_date"]),
        text=text,
    )


def retrieve(
    question: str,
    *,
    matched_drugs: list[str] | None = None,
    collection: Any = None,
    embedder: Any = None,
    csv_path: Path = DEFAULT_CSV,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    top_k: int = 8,
) -> tuple[list[Chunk], float | None]:
    """Retrieve top_k chunks filtered to matched drugs.

    Returns (chunks, top_rerank_score) where top_rerank_score is None in dense-only mode.
    """
    if matched_drugs is None:
        matched_drugs = match_drugs(question, csv_path=csv_path)
    if not matched_drugs:
        return [], None

    if collection is None:
        client = chromadb.PersistentClient(path=str(chroma_dir))
        collection = client.get_collection(name=COLLECTION_NAME)
    if embedder is None:
        embedder = get_embedder()

    query_vec = embedder.encode([_BGE_QUERY_PREFIX + question], normalize_embeddings=True)[0]
    query_emb = query_vec.tolist() if hasattr(query_vec, "tolist") else list(query_vec)

    res = collection.query(
        query_embeddings=[query_emb],
        n_results=top_k,
        where={"drug_id": {"$in": matched_drugs}},
        include=["documents", "metadatas"],
    )

    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    chunks = [_meta_to_chunk(meta, doc) for meta, doc in zip(metas, docs, strict=True)]
    return chunks, None
