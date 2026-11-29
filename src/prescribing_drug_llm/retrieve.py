"""Drug dictionary matching and hybrid (dense + BM25 + RRF + reranker) retrieval."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

import chromadb
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder

from prescribing_drug_llm.build_index import (
    COLLECTION_NAME,
    DEFAULT_CHROMA_DIR,
    get_embedder,
)
from prescribing_drug_llm.chunk import DEFAULT_CHUNKS_PATH, DEFAULT_CSV, Chunk

_BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
RERANK_MODEL_NAME = "BAAI/bge-reranker-base"

_SECTION_BOOST_RULES: list[tuple[re.Pattern[str], set[str]]] = [
    (re.compile(r"\b(?:dos(?:e|ing|age)|renal|hepatic|crcl|egfr)\b", re.I), {"2", "8", "12"}),
    (re.compile(r"\b(?:interact\w*|concomitant\w*|with)\b", re.I), {"7"}),
    (re.compile(r"\b(?:pregnan\w*|lactat\w*|breastfeed\w*|pediatric|geriatric)\b", re.I), {"8"}),
    (re.compile(r"\bcontraindicat\w*\b", re.I), {"4"}),
]


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def get_reranker(model_name: str = RERANK_MODEL_NAME) -> CrossEncoder:
    """Load the local BGE cross-encoder reranker, preferring the local cache."""
    try:
        return CrossEncoder(model_name, local_files_only=True)
    except Exception:
        return CrossEncoder(model_name)


def load_chunks(chunks_path: Path = DEFAULT_CHUNKS_PATH) -> list[Chunk]:
    """Load all chunks from chunks.jsonl."""
    if not chunks_path.exists():
        return []
    chunks: list[Chunk] = []
    with chunks_path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                chunks.append(Chunk(**json.loads(line)))
    return chunks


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


def _boosted_sections(question: str) -> set[str]:
    boosted: set[str] = set()
    for pattern, secs in _SECTION_BOOST_RULES:
        if pattern.search(question):
            boosted.update(secs)
    return boosted


def build_bm25_by_drug(chunks: list[Chunk]) -> dict[str, tuple[list[Chunk], BM25Okapi]]:
    """Build per-drug BM25Okapi indexes once at startup."""
    by_drug: dict[str, list[Chunk]] = {}
    for chunk in chunks:
        by_drug.setdefault(chunk.drug_id, []).append(chunk)
    return {
        drug_id: (drug_chunks, BM25Okapi([_tokenize(c.text) for c in drug_chunks]))
        for drug_id, drug_chunks in by_drug.items()
    }


def _bm25_search(
    question: str,
    chunks: list[Chunk] | None,
    matched_drugs: list[str],
    top_n: int = 30,
    bm25_by_drug: dict[str, tuple[list[Chunk], BM25Okapi]] | None = None,
) -> list[Chunk]:
    """Run drug-filtered BM25 over chunks and return the top_n candidates."""
    q_tokens = _tokenize(question)
    if bm25_by_drug is not None:
        if not q_tokens:
            fallback: list[Chunk] = []
            for drug_id in matched_drugs:
                drug_chunks, _ = bm25_by_drug.get(drug_id, ([], None))
                fallback.extend(drug_chunks)
            return fallback[:top_n]

        scored_pairs: list[tuple[Chunk, float]] = []
        for drug_id in matched_drugs:
            entry = bm25_by_drug.get(drug_id)
            if entry is None:
                continue
            drug_chunks, bm25 = entry
            scores = bm25.get_scores(q_tokens)
            scored_pairs.extend(
                (chunk, float(score)) for chunk, score in zip(drug_chunks, scores, strict=True)
            )
        scored_pairs.sort(key=lambda x: x[1], reverse=True)
        return [c for c, _ in scored_pairs[:top_n]]

    wanted = set(matched_drugs)
    candidates = [c for c in (chunks or []) if c.drug_id in wanted]
    if not candidates:
        return []
    if not q_tokens:
        return candidates[:top_n]
    corpus_tokens = [_tokenize(c.text) for c in candidates]
    bm25 = BM25Okapi(corpus_tokens)
    scores = bm25.get_scores(q_tokens)
    ranked = sorted(zip(candidates, scores, strict=True), key=lambda x: x[1], reverse=True)
    return [c for c, _ in ranked[:top_n]]


def _select_with_pair_floor(
    scored: list[tuple[Chunk, float]],
    matched_drugs: list[str],
    top_k: int,
) -> list[Chunk]:
    """Pick top_k chunks while guaranteeing >=2 chunks per drug on pair questions."""
    if len(matched_drugs) != 2:
        return [c for c, _ in scored[:top_k]]

    selected: list[Chunk] = []
    seen: set[str] = set()
    for drug_id in matched_drugs:
        count = 0
        for c, _ in scored:
            if c.drug_id == drug_id and c.chunk_id not in seen:
                selected.append(c)
                seen.add(c.chunk_id)
                count += 1
                if count >= 2:
                    break

    for c, _ in scored:
        if len(selected) >= top_k:
            break
        if c.chunk_id not in seen:
            selected.append(c)
            seen.add(c.chunk_id)

    score_map = {c.chunk_id: s for c, s in scored}
    selected.sort(key=lambda c: score_map[c.chunk_id], reverse=True)
    return selected[:top_k]


def retrieve(
    question: str,
    *,
    matched_drugs: list[str] | None = None,
    collection: Any = None,
    embedder: Any = None,
    reranker: Any = None,
    all_chunks: list[Chunk] | None = None,
    bm25_by_drug: dict[str, tuple[list[Chunk], BM25Okapi]] | None = None,
    drug_aliases: list[tuple[str, list[str]]] | None = None,
    mode: str = "dense",
    csv_path: Path = DEFAULT_CSV,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
    top_k: int = 8,
) -> tuple[list[Chunk], float | None]:
    """Retrieve top_k chunks filtered to matched drugs (dense or hybrid+rerank)."""
    if matched_drugs is None:
        matched_drugs = match_drugs(question, drug_aliases=drug_aliases, csv_path=csv_path)
    if not matched_drugs:
        return [], None

    if collection is None:
        client = chromadb.PersistentClient(path=str(chroma_dir))
        collection = client.get_collection(name=COLLECTION_NAME)
    if embedder is None:
        embedder = get_embedder()

    n_dense = 30 if mode == "hybrid" else top_k
    query_vec = embedder.encode([_BGE_QUERY_PREFIX + question], normalize_embeddings=True)[0]
    query_emb = query_vec.tolist() if hasattr(query_vec, "tolist") else list(query_vec)

    res = collection.query(
        query_embeddings=[query_emb],
        n_results=n_dense,
        where={"drug_id": {"$in": matched_drugs}},
        include=["documents", "metadatas"],
    )
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    dense_chunks = [_meta_to_chunk(meta, doc) for meta, doc in zip(metas, docs, strict=True)]

    if mode != "hybrid":
        return dense_chunks[:top_k], None

    if bm25_by_drug is None and all_chunks is None:
        all_chunks = load_chunks(chunks_path)
    bm25_chunks = _bm25_search(
        question,
        all_chunks,
        matched_drugs,
        top_n=30,
        bm25_by_drug=bm25_by_drug,
    )

    rrf_scores: dict[str, float] = {}
    by_id: dict[str, Chunk] = {}
    for rank, chunk in enumerate(dense_chunks, start=1):
        by_id[chunk.chunk_id] = chunk
        rrf_scores[chunk.chunk_id] = rrf_scores.get(chunk.chunk_id, 0.0) + 1.0 / (60 + rank)
    for rank, chunk in enumerate(bm25_chunks, start=1):
        by_id[chunk.chunk_id] = chunk
        rrf_scores[chunk.chunk_id] = rrf_scores.get(chunk.chunk_id, 0.0) + 1.0 / (60 + rank)

    boosted = _boosted_sections(question)
    if boosted:
        for cid, chunk in by_id.items():
            major = chunk.section_number.split(".")[0]
            if major in boosted:
                rrf_scores[cid] += 0.015

    fused = [by_id[cid] for cid, _ in sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)]
    candidates = fused[:20]
    if not candidates:
        return [], None

    if reranker is None:
        reranker = get_reranker()
    pairs = [(question, c.text) for c in candidates]
    raw_scores = reranker.predict(pairs)
    scored = sorted(
        zip(candidates, [float(s) for s in raw_scores], strict=True),
        key=lambda x: x[1],
        reverse=True,
    )
    top_score = scored[0][1]
    selected = _select_with_pair_floor(scored, matched_drugs, top_k=top_k)
    return selected, top_score
