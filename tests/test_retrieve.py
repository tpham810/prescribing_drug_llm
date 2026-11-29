"""Unit tests for drug matching and ChromaDB dense retrieval."""

from __future__ import annotations

import chromadb
import numpy as np

from prescribing_drug_llm.build_index import COLLECTION_NAME, index_chunks
from prescribing_drug_llm.chunk import Chunk
from prescribing_drug_llm.retrieve import build_bm25_by_drug, match_drugs, retrieve


class _StubEmbedder:
    """Deterministic lightweight embedder for offline unit tests."""

    def encode(self, texts: list[str], normalize_embeddings: bool = True) -> np.ndarray:
        vecs = []
        for t in texts:
            low = t.lower()
            v = np.array(
                [
                    1.0 if "apixaban" in low or "dose" in low else 0.1,
                    1.0 if "warfarin" in low or "bleeding" in low else 0.1,
                    1.0 if "omeprazole" in low or "clopidogrel" in low else 0.1,
                    0.5,
                ],
                dtype=np.float32,
            )
            if normalize_embeddings:
                v = v / np.linalg.norm(v)
            vecs.append(v)
        return np.stack(vecs)


def _sample_chunks() -> list[Chunk]:
    return [
        Chunk(
            chunk_id="apixaban-2.1-001",
            drug_id="apixaban",
            section_number="2.1",
            section_title="Recommended Dose",
            page_start=3,
            page_end=3,
            is_table=False,
            label_revision_date="2026-11",
            text="The recommended dose of ELIQUIS (apixaban) is 5 mg taken orally twice daily.",
        ),
        Chunk(
            chunk_id="warfarin-5.1-001",
            drug_id="warfarin",
            section_number="5.1",
            section_title="Hemorrhage",
            page_start=5,
            page_end=5,
            is_table=False,
            label_revision_date="2013-03",
            text="Warfarin can cause major or fatal bleeding.",
        ),
        Chunk(
            chunk_id="clopidogrel-7.1-001",
            drug_id="clopidogrel",
            section_number="7.1",
            section_title="CYP2C19 Inhibitors",
            page_start=10,
            page_end=10,
            is_table=False,
            label_revision_date="2025-06",
            text="Avoid concomitant use of Plavix with omeprazole.",
        ),
    ]


def test_match_drugs_handles_brand_generic_case_pair_and_boundaries() -> None:
    """Whole-word matching works for brand, generic, mixed case, pairs, and non-matches."""
    assert match_drugs("What is the ELIQUIS dose?") == ["apixaban"]
    assert match_drugs("apixaban renal dosing") == ["apixaban"]
    assert set(match_drugs("Can clopidogrel be taken with Prilosec?")) == {
        "clopidogrel",
        "omeprazole",
    }
    assert match_drugs("What is the ibuprofen dose?") == []
    assert match_drugs("Discuss warfarinization protocols") == []


def test_retrieve_filters_to_matched_drugs_only() -> None:
    """Chroma retrieval returns only chunks belonging to the matched drug_ids."""
    client = chromadb.EphemeralClient()
    embedder = _StubEmbedder()
    chunks = _sample_chunks()
    index_chunks(chunks, client=client, embedder=embedder)
    collection = client.get_collection(name=COLLECTION_NAME)

    got, score = retrieve(
        "What is the apixaban dose?",
        collection=collection,
        embedder=embedder,
        top_k=8,
    )
    assert score is None
    assert len(got) == 1
    assert got[0].drug_id == "apixaban"


class _StubReranker:
    """Deterministic stub cross-encoder for offline hybrid retrieval tests."""

    def predict(self, pairs: list[tuple[str, str]]) -> list[float]:
        scores: list[float] = []
        for q, text in pairs:
            score = 1.0 if any(w in text.lower() for w in q.lower().split() if len(w) > 4) else -3.0
            scores.append(score)
        return scores


def test_hybrid_pair_question_returns_both_drugs() -> None:
    """Pair questions in hybrid mode return at least 2 chunks per drug when available."""
    chunks = _sample_chunks() + [
        Chunk(
            chunk_id="clopidogrel-5.1-001",
            drug_id="clopidogrel",
            section_number="5.1",
            section_title="Diminished Antiplatelet Activity",
            page_start=6,
            page_end=6,
            is_table=False,
            label_revision_date="2025-06",
            text="Concomitant use of omeprazole reduces clopidogrel active metabolite.",
        ),
        Chunk(
            chunk_id="omeprazole-7.1-001",
            drug_id="omeprazole",
            section_number="7.1",
            section_title="Clopidogrel Interaction",
            page_start=12,
            page_end=12,
            is_table=False,
            label_revision_date="2024-03",
            text="Avoid concomitant use of Prilosec with clopidogrel.",
        ),
        Chunk(
            chunk_id="omeprazole-12.3-001",
            drug_id="omeprazole",
            section_number="12.3",
            section_title="Pharmacokinetics",
            page_start=18,
            page_end=18,
            is_table=False,
            label_revision_date="2024-03",
            text="Omeprazole inhibits CYP2C19 metabolism of clopidogrel.",
        ),
    ]
    client = chromadb.EphemeralClient()
    embedder = _StubEmbedder()
    index_chunks(chunks, client=client, embedder=embedder)
    collection = client.get_collection(name=COLLECTION_NAME)

    got, top_score = retrieve(
        "Can clopidogrel be taken with omeprazole?",
        collection=collection,
        embedder=embedder,
        reranker=_StubReranker(),
        all_chunks=chunks,
        mode="hybrid",
        top_k=4,
    )
    assert top_score is not None
    drug_ids = [c.drug_id for c in got]
    assert drug_ids.count("clopidogrel") >= 2
    assert drug_ids.count("omeprazole") >= 2


def test_rebuilding_index_leaves_no_duplicates() -> None:
    """Running index_chunks twice leaves the exact same chunk count."""
    client = chromadb.EphemeralClient()
    embedder = _StubEmbedder()
    chunks = _sample_chunks()

    index_chunks(chunks, client=client, embedder=embedder)
    index_chunks(chunks, client=client, embedder=embedder)

    collection = client.get_collection(name=COLLECTION_NAME)
    assert collection.count() == len(chunks)


def test_hybrid_search_uses_prebuilt_bm25_by_drug() -> None:
    """Hybrid search works with prebuilt per-drug BM25 indexes and all_chunks=None."""
    chunks = _sample_chunks() + [
        Chunk(
            chunk_id="clopidogrel-5.1-001",
            drug_id="clopidogrel",
            section_number="5.1",
            section_title="Diminished Antiplatelet Activity",
            page_start=6,
            page_end=6,
            is_table=False,
            label_revision_date="2025-06",
            text="Concomitant use of omeprazole reduces clopidogrel active metabolite.",
        ),
        Chunk(
            chunk_id="omeprazole-7.1-001",
            drug_id="omeprazole",
            section_number="7.1",
            section_title="Clopidogrel Interaction",
            page_start=12,
            page_end=12,
            is_table=False,
            label_revision_date="2024-03",
            text="Avoid concomitant use of Prilosec with clopidogrel.",
        ),
        Chunk(
            chunk_id="omeprazole-12.3-001",
            drug_id="omeprazole",
            section_number="12.3",
            section_title="Pharmacokinetics",
            page_start=18,
            page_end=18,
            is_table=False,
            label_revision_date="2024-03",
            text="Omeprazole inhibits CYP2C19 metabolism of clopidogrel.",
        ),
    ]
    client = chromadb.EphemeralClient()
    embedder = _StubEmbedder()
    index_chunks(chunks, client=client, embedder=embedder)
    collection = client.get_collection(name=COLLECTION_NAME)
    bm25_by_drug = build_bm25_by_drug(chunks)

    got, top_score = retrieve(
        "Can clopidogrel be taken with omeprazole?",
        collection=collection,
        embedder=embedder,
        reranker=_StubReranker(),
        all_chunks=None,
        bm25_by_drug=bm25_by_drug,
        mode="hybrid",
        top_k=4,
    )
    assert top_score is not None
    drug_ids = [c.drug_id for c in got]
    assert drug_ids.count("clopidogrel") >= 2
    assert drug_ids.count("omeprazole") >= 2
