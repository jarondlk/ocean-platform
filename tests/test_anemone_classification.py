from copy import deepcopy
import json

import pytest


from preprocessing.anemone_classification import (
    MAX_REVIEW_BYTES,
    ReviewError,
    build_review_lineage,
    canonical_sha256,
    parse_review,
    parse_review_lineage,
    read_review,
    validate_sample_classification,
    validate_sample_review_lineage,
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
