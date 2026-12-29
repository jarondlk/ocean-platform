from __future__ import annotations

import numpy as np
import pytest

from retrieval.contract import RetrievalBackendError
from retrieval.local_retriever import LocalRetriever


def test_local_search_keeps_weight_rrf_and_order_contract(monkeypatch):
    # FTS ranks a before b; vectors rank b before a. Equal fusion scores must
    # therefore use doc_id as the final deterministic tie-breaker.
    local = LocalRetriever()
    local.documents = [
        {"doc_id": "a", "source_type": "ctd", "title": "a", "text": "query query"},
        {"doc_id": "b", "source_type": "ctd", "title": "b", "text": "query"},
    ]
    local.bm25.fit([row["text"] for row in local.documents])
    local._embed_available = True
    local._embeddings = np.array([[0.0, 1.0], [1.0, 0.0]], dtype="float32")
    monkeypatch.setattr("db.vector_store.embed_text", lambda _query: [1.0, 0.0])
    local_results = local.search(
        "query", vector_weight=0.2, fts_weight=0.2, rrf_k=10
    )

    expected_score = 0.5 / 11 + 0.5 / 12
    assert [row["doc_id"] for row in local_results] == ["a", "b"]
    assert [row["score"] for row in local_results] == pytest.approx(
        [expected_score, expected_score]
    )
    assert local_results[0]["rank_sources"] == {"vector": 2, "fts": 1}


def test_local_vector_failure_recovers_with_fts_and_vector_only_fails_closed():
    local = LocalRetriever()
    local.documents = [
        {"doc_id": "a", "source_type": "ctd", "title": "a", "text": "query"}
    ]
    local.bm25.fit(["query"])

    assert [row["doc_id"] for row in local.search("query")] == ["a"]
    assert local.search("absent-term") == []
    with pytest.raises(RetrievalBackendError, match="vector"):
        local.search("query", vector_weight=1, fts_weight=0)
