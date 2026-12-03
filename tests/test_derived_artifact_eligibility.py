"""Offline C02 regressions: generation is a candidate, never automatic approval."""
from __future__ import annotations

import hashlib
import json

import pytest

import config
from orchestration import unified
from preprocessing import derived_artifacts as derived


@pytest.fixture
def local_roots(tmp_path, monkeypatch):
    for name in ("ANALYSIS_DIR", "RELIABILITY_DIR", "NORMALIZED_DIR", "SERVING_DIR"):
        root = tmp_path / name.lower()
        root.mkdir()
        monkeypatch.setattr(config, name, root)
    return tmp_path


def operation(inputs=None):
    return {"status": "computed", "method_version": derived.CURRENT_METHODS["taxa_env_correlation"],
            "inputs": inputs or {"fixture://full-abundance": "a" * 64}, "parameters": {"synthetic": True}}


def candidate(inputs=None):
    return derived.stamp_document({"id": "analysis_taxa_env_correlations", "analysis_type": "taxa_env_correlation",
                                   "title": "Synthetic correlation", "text": "SYNTHETIC_DERIVED_MARKER"},
                                  "taxa_env_correlation", operation(inputs))


def decision(generation):
    return {"reviewer": "Synthetic test reviewer", "rationale": "Offline eligibility regression; no scientific approval.",
            "references": ["fixture://C02"], "evidence_sha256": generation}


def reviewed(document):
    return derived.review_document(document, decision(document["derived_artifact"]["generation_sha256"]))


def test_regeneration_requires_an_explicit_bound_decision(local_roots):
    document = candidate()
    assert derived.document_eligibility(document).status == "review_required"
    selected = reviewed(document)
    assert derived.document_eligibility(selected).eligible
    assert selected["derived_artifact"]["scientific_approval"] is False
    with pytest.raises(ValueError, match="exact regenerated"):
        derived.review_document(document, decision("b" * 64))


@pytest.mark.parametrize("change", ["output", "inputs", "method", "review", "namespace"])
def test_tampering_or_receipt_substitution_cannot_restore_eligibility(local_roots, change):
    document = reviewed(candidate())
    raw = document["derived_artifact"]
    if change == "output":
        document["text"] = "different scientific result"
    elif change == "inputs":
        raw["inputs"]["fixture://full-abundance"] = "b" * 64
    elif change == "method":
        raw["method_version"] = "legacy-v1"
    elif change == "review":
        raw["review"]["evidence_sha256"] = "b" * 64
    else:
        document["derived_artifact"] = derived.stamp_document(
            derived._document_payload(document), "sst_ctd_validation",
            {**operation(), "method_version": derived.CURRENT_METHODS["sst_ctd_validation"]})["derived_artifact"]
    assert not derived.document_eligibility(document).eligible


def test_stale_selected_inputs_require_regeneration(local_roots):
    document = reviewed(candidate())
    assert derived.document_eligibility(document, expected_inputs={"fixture://full-abundance": "b" * 64}).status == "stale_inputs"


@pytest.mark.parametrize("kind", ["invalidated", "superseded"])
def test_invalidation_preserves_history_and_cannot_be_reauthorized(local_roots, kind):
    original = reviewed(candidate())
    changed = derived.invalidate_document(original, "Scientific method changed.",
                                          superseded_by="b" * 64 if kind == "superseded" else None)
    assert changed["text"] == original["text"]
    assert changed["derived_artifact"]["review"] == original["derived_artifact"]["review"]
    assert derived.document_eligibility(changed).status == kind
    with pytest.raises(ValueError, match="Invalidated historical"):
        reviewed(changed)


@pytest.mark.parametrize("role", ["analysis", "reliability", "linked", "primary"])
def test_unversioned_derived_documents_cannot_bypass_prompt_selection(local_roots, monkeypatch, role):
    document = {"id": "reliability_corroboration_summary", "analysis_type": "corroboration", "title": "Old tiers",
                "source_type": "reliability", "text": "SYNTHETIC_DERIVED_MARKER verified"}
    monkeypatch.setattr(unified, "analysis_context_documents", lambda query: [document] if role == "analysis" else [])
    monkeypatch.setattr(unified, "reliability_context_documents", lambda query: [document] if role == "reliability" else [])
    prompt, manifest = unified.build_prompt_with_context("temperature", [document] if role == "primary" else [],
                                                         linked_results=[document] if role == "linked" else [])
    assert "SYNTHETIC_DERIVED_MARKER" not in prompt
    assert any(row["reason"] == "legacy_unversioned" and row["role"] == role for row in manifest["omitted"])


def test_unknown_derived_types_fail_closed_and_unaffected_trends_survive(local_roots):
    assert not derived.document_eligibility({"id": "renamed", "analysis_type": "unknown"}, role="analysis").eligible
    assert derived.document_eligibility({"analysis_type": "ctd_temporal_trends"}, role="analysis").eligible


def test_history_snapshot_retains_bytes_and_blocks_copied_reviewed_generations(local_roots, monkeypatch):
    document = reviewed(candidate())
    monkeypatch.setattr(derived, "current_method_inputs", lambda method: document["derived_artifact"]["inputs"])
    current = config.ANALYSIS_DIR / "analysis_documents.jsonl"
    original = (json.dumps(document) + "\n").encode()
    current.write_bytes(original)
    assert unified._read_context_documents(current)
    history = derived.retain_artifact_history(config.ANALYSIS_DIR, [current.name])
    archived = config.ANALYSIS_DIR / "derived_history" / history["generation_sha256"] / current.name
    assert archived.read_bytes() == original
    assert history["files"][current.name] == hashlib.sha256(original).hexdigest()
    assert not unified._read_context_documents(archived)
    assert unified._read_context_documents(archived, include_ineligible=True)[0]["derived_eligibility"]["status"] == "superseded"
    # Even an unchanged copy of the formerly reviewed bytes cannot restore it.
    assert not unified._read_context_documents(current)
    alias = local_roots / "history-alias.jsonl"
    alias.symlink_to(archived)
    assert not unified._read_context_documents(alias)


@pytest.mark.parametrize("payload", ["not JSON", '{"schema_version": 1, "superseded_generations": "not-a-list"}',
                                     '{"schema_version": 1, "superseded_generations": ["bad-hash"]}'])
def test_corrupt_invalidation_registry_cannot_authorize_a_reviewed_generation(local_roots, payload):
    document = reviewed(candidate())
    (config.ANALYSIS_DIR / "derived_invalidations.json").write_text(payload)
    assert derived.document_eligibility(document).status == "invalid_registry"


def test_unvalidated_gap_cannot_borrow_a_current_method_or_review(local_roots):
    gap = derived.stamp_document({"id": "reliability_gap_interpolation", "analysis_type": "gap_interpolation", "text": "Old estimate"},
                                 "gap_interpolation", operation())
    assert derived.document_eligibility(gap).status == "legacy_method"
    with pytest.raises(ValueError, match="not eligible"):
        reviewed(gap)


