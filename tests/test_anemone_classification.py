from copy import deepcopy
import json
import lzma
from pathlib import Path

import pandas as pd
import pytest


from preprocessing.anemone import (
    AnemoneNormalizationError,
    build_anemone_bundle,
    normalize_anemone_snapshot,
    resolve_normalized_bundle,
)
from preprocessing.anemone_classification import (
    MAX_REVIEW_BYTES,
    ReviewError,
    build_review_lineage,
    canonical_sha256,
    parse_review,
    parse_review_lineage,
    read_review,
    review_template,
    sample_kind_control_status,
    validate_sample_classification,
    validate_sample_review_lineage,
)
from tests.test_anemone_normalization import _acquire_snapshot
from tests.test_anemone_ingestion import PROJECT, RUN, SAMPLE


def _remove_classification(payloads):
    path = f"/dist/MiFish/ANEMONE/{PROJECT}/{RUN}/{SAMPLE}/sample.tsv.xz"
    rows = lzma.decompress(payloads[path]).decode().splitlines()
    payloads[path] = lzma.compress(
        ("\n".join(row for row in rows if "\tsample_type\t" not in row) + "\n").encode()
    )


def approve_fixture(draft, kind="environmental"):
    """Synthetic test review only; never approves a real provider sample."""
    review = deepcopy(draft)
    review["status"] = "approved"
    for decision in review["decisions"]:
        decision.update(
            sample_kind=kind,
            reviewer="Fixture researcher",
            reviewed_at="2026-09-03T08:00:00Z",
            rationale="Synthetic fixture protocol confirms this sample category.",
        )
        decision["evidence"] = decision["evidence"][:1]
    return parse_review(json.dumps(review).encode())


@pytest.fixture
def unknown_snapshot(tmp_path):
    raw = tmp_path / "raw"
    sid, contract = _acquire_snapshot(raw, mutate=_remove_classification)
    draft = review_template(sid, raw_root=raw, contract=contract)
    return sid, dict(raw_root=raw, contract=contract), draft


def test_draft_is_read_only_unapproved_and_source_remains_unknown(
    unknown_snapshot, tmp_path
):
    sid, kwargs, draft = unknown_snapshot
    assert draft["status"] == "draft"
    assert draft["decisions"][0]["sample_kind"] == "unknown"
    assert draft["decisions"][0]["reviewer"] == ""
    with pytest.raises(ReviewError):
        parse_review(json.dumps(draft).encode())
    with pytest.raises(AnemoneNormalizationError, match="unapproved"):
        normalize_anemone_snapshot(
            sid,
            **kwargs,
            classification_review=draft,
            execute=True,
            normalized_root=tmp_path / "normalized",
        )
    assert not (tmp_path / "normalized").exists()
    bundle = build_anemone_bundle(sid, **kwargs)
    assert bundle.frames["edna_sample"].iloc[0]["sample_kind"] == "unknown"
    assert bundle.frames["edna_sample"].iloc[0]["classification_review_json"] is None
    assert bundle.frames["edna_anchor_event"].empty


@pytest.mark.parametrize(
    "kind", ["negative_control", "positive_control", "mock_community"]
)
def test_reviewed_controls_never_gain_environmental_anchor(unknown_snapshot, kind):
    sid, kwargs, draft = unknown_snapshot
    bundle = build_anemone_bundle(
        sid, **kwargs, classification_review=approve_fixture(draft, kind)
    )
    sample = bundle.frames["edna_sample"].iloc[0]
    assert sample["sample_kind"] == kind and bool(sample["is_control"])
    assert bundle.frames["edna_anchor_event"].empty


def test_reviewed_unknown_round_trips_without_boolean_coercion(
    unknown_snapshot, tmp_path
):
    sid, kwargs, draft = unknown_snapshot
    review = approve_fixture(draft, "unknown")
    result = normalize_anemone_snapshot(
        sid,
        **kwargs,
        execute=True,
        classification_review=review,
        normalized_root=tmp_path / "normalized",
    )

    _, manifest = resolve_normalized_bundle(
        result["normalization_id"],
        normalized_root=tmp_path / "normalized",
    )
    bundle = build_anemone_bundle(sid, **kwargs, classification_review=review)
    sample = bundle.frames["edna_sample"].iloc[0]

    assert manifest["classification_review"] == review
    assert sample["sample_kind"] == "unknown"
    assert sample_kind_control_status(sample["sample_kind"]) is None
    assert pd.isna(sample["is_control"])
    lineage = validate_sample_review_lineage(
        sample["classification_review_json"],
        sample_kind=sample["sample_kind"],
        is_control=sample["is_control"],
        classification_basis=sample["classification_basis"],
        source_snapshot_id=sample["source_snapshot_id"],
        provider_sample_id=sample["provider_sample_id"],
    )
    assert lineage["decision"]["sample_kind"] == "unknown"


@pytest.mark.parametrize("change", ["snapshot", "sample", "sha", "row", "key", "value"])
def test_review_rejects_wrong_evidence_scope(unknown_snapshot, change):
    sid, kwargs, draft = unknown_snapshot
    review = approve_fixture(draft)
    decision = review["decisions"][0]
    if change == "snapshot":
        review["source_snapshot_id"] = "a" * 64
    elif change == "sample":
        decision["provider_sample_id"] = "different-sample"
    else:
        decision["evidence"][0][
            {"sha": "source_sha256", "row": "row_number"}.get(change, change)
        ] = "a" * 64 if change == "sha" else 9999 if change == "row" else "incorrect"
    with pytest.raises(AnemoneNormalizationError) as exc:
        build_anemone_bundle(sid, **kwargs, classification_review=review)
    assert exc.value.code == "classification_review_invalid"


def test_review_cannot_override_provider_classification(tmp_path):
    raw = tmp_path / "raw"
    sid, contract = _acquire_snapshot(raw)
    assert review_template(sid, raw_root=raw, contract=contract)["decisions"] == []
    review = minimal_review()
    review["source_snapshot_id"] = sid
    review["decisions"][0]["provider_sample_id"] = SAMPLE
    with pytest.raises(AnemoneNormalizationError, match="override"):
        build_anemone_bundle(
            sid, raw_root=raw, contract=contract, classification_review=review
        )


def minimal_review():
    return {
        "schema_version": 1,
        "status": "approved",
        "source_snapshot_id": "a" * 64,
        "decisions": [
            {
                "provider_sample_id": "fixture",
                "sample_kind": "environmental",
                "reviewer": "Fixture reviewer",
                "reviewed_at": "2026-09-03T08:00:00+00:00",
                "rationale": "Synthetic protocol confirms sample type.",
                "evidence": [
                    {
                        "source_role": "sample_metadata",
                        "source_sha256": "b" * 64,
                        "row_number": 2,
                        "key": "sample_type",
                        "value": "fixture_field",
                    }
                ],
            }
        ],
    }


@pytest.mark.parametrize(
    ("sample_kind", "is_control"),
    [
        ("environmental", False),
        ("negative_control", True),
        ("positive_control", True),
        ("mock_community", True),
        ("unknown", None),
        ("unknown", float("nan")),
    ],
)
def test_canonical_sample_kind_control_mapping(sample_kind, is_control):
    assert validate_sample_classification(sample_kind, is_control) is (
        None if sample_kind == "unknown" else sample_kind != "environmental"
    )


@pytest.mark.parametrize(
    ("sample_kind", "is_control"),
    [("environmental", None), ("unknown", False), ("negative_control", False)],
)
def test_inconsistent_sample_kind_control_mapping_is_rejected(sample_kind, is_control):
    with pytest.raises(ReviewError, match="inconsistent"):
        validate_sample_classification(sample_kind, is_control)


def test_review_lineage_is_strict_and_digest_bound():
    review = minimal_review()
    decision = review["decisions"][0]
    decision.update(
        review_id="00000000-0000-4000-8000-000000000001",
        review_version=2,
        review_content_sha256="c" * 64,
    )
    review = parse_review(json.dumps(review).encode())
    lineage = build_review_lineage(
        review,
        review["decisions"][0],
        provider_classification_basis="no_reviewed_classification_metadata",
    )
    assert parse_review_lineage(json.dumps(lineage)) == lineage

    tampered = deepcopy(lineage)
    tampered["decision"]["review_content_sha256"] = "d" * 64
    with pytest.raises(ReviewError, match="digest"):
        parse_review_lineage(json.dumps(tampered))

    tampered = deepcopy(lineage)
    tampered["unexpected"] = True
    with pytest.raises(ReviewError):
        parse_review_lineage(json.dumps(tampered))

    basis = "review:" + canonical_sha256(lineage)
    with pytest.raises(ReviewError, match="identity"):
        validate_sample_review_lineage(
            json.dumps(lineage),
            sample_kind="environmental",
            is_control=False,
            classification_basis=basis,
            source_snapshot_id=lineage["source_snapshot_id"],
            provider_sample_id=decision["provider_sample_id"],
            expected_review_content_sha256="d" * 64,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("reviewer", " "),
        ("reviewed_at", "2026-09-03"),
        ("reviewed_at", "not-a-time"),
        ("rationale", ""),
        ("sample_kind", "field"),
        ("evidence", []),
        ("is_control", False),
    ],
)
def test_invalid_decisions_are_sanitized(field, value):
    review = minimal_review()
    review["decisions"][0][field] = value
    with pytest.raises(ReviewError) as exc:
        parse_review(json.dumps(review).encode())
    assert "Fixture reviewer" not in str(exc.value)


def test_review_rejects_duplicates_oversize_symlinks_and_unknown_fields(tmp_path):
    review = minimal_review()
    review["decisions"].append(deepcopy(review["decisions"][0]))
    with pytest.raises(ReviewError, match="duplicate samples"):
        parse_review(json.dumps(review).encode())
    review = minimal_review()
    review["decisions"][0]["evidence"] *= 2
    with pytest.raises(ReviewError, match="duplicate evidence"):
        parse_review(json.dumps(review).encode())
    with pytest.raises(ReviewError):
        parse_review(b'{"status":"draft","status":"approved"}')
    path = tmp_path / "large.json"
    path.write_bytes(b" " * (MAX_REVIEW_BYTES + 1))
    with pytest.raises(ReviewError, match="limit"):
        read_review(path)
    link = tmp_path / "link.json"
    link.symlink_to(path)
    with pytest.raises(ReviewError, match="regular file"):
        read_review(link)


def test_review_manifest_tamper_is_rejected(unknown_snapshot, tmp_path):
    sid, kwargs, draft = unknown_snapshot
    result = normalize_anemone_snapshot(
        sid,
        **kwargs,
        classification_review=approve_fixture(draft),
        execute=True,
        normalized_root=tmp_path / "normalized",
    )
    path = Path(result["bundle_path"]) / "normalization_manifest.json"
    manifest = json.loads(path.read_text())
    manifest["classification_review"]["decisions"][0]["reviewer"] = "Different reviewer"
    path.write_text(json.dumps(manifest))
    with pytest.raises(AnemoneNormalizationError, match="inconsistent"):
        resolve_normalized_bundle(
            result["normalization_id"], normalized_root=tmp_path / "normalized"
        )


