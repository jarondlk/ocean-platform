"""Synthetic ANEMONE eDNA frames shared by the eDNA analysis tests."""

from __future__ import annotations

import pandas as pd


def _hash(character: str) -> str:
    return character * 64


def _frames(unique: str) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    snapshot_id = _hash("a")
    source_file_id = _hash("b")
    sample_id = _hash("c")
    assay_id = _hash("d")
    detection_id = _hash("e")
    standard_id = _hash("f")
    common = {
        "source_snapshot_id": snapshot_id,
        "source_file_id": source_file_id,
        "active": True,
        "first_seen_snapshot_id": snapshot_id,
        "last_seen_snapshot_id": snapshot_id,
        "scientific_content_sha256": _hash("1"),
        "source_row_hash": _hash("2"),
    }
    frames = {
        "external_source_snapshot": pd.DataFrame(
            [
                {
                    "snapshot_id": snapshot_id,
                    "provider": "anemone",
                    "source_family": "edna_metabarcoding",
                    "scope_url": (
                        "https://db.anemone.bio/dist/MiFish/ANEMONE/"
                        f"project-{unique}/run-{unique}/sample-{unique}"
                    ),
                    "scope_level": "sample",
                    "source_collection_sha256": _hash("3"),
                    "contract_version": 1,
                    "contract_sha256": _hash("4"),
                    "selection_policy": "interpreted_tsv_only",
                    "generated_at": "2026-09-01T00:00:00+00:00",
                    "file_count": 1,
                    "selected_file_count": 1,
                    "total_bytes": 10,
                    "status": "complete",
                    "manifest_sha256": _hash("5"),
                    "manifest_summary_json": "{}",
                }
            ]
        ),
        "external_source_file": pd.DataFrame(
            [
                {
                    "source_file_id": source_file_id,
                    "snapshot_id": snapshot_id,
                    "relative_path": "sample/community_qc_target.tsv.xz",
                    "source_url": "https://db.anemone.bio/dist/example",
                    "sample_name": f"sample-{unique}",
                    "role": "community_qc",
                    "selection_status": "selected",
                    "size_bytes": 10,
                    "etag": "fixture",
                    "last_modified": "2026-09-01T00:00:00Z",
                    "sha256": _hash("6"),
                    "validation_status": "valid",
                    "row_count": 1,
                }
            ]
        ),
        "edna_sample": pd.DataFrame(
            [
                {
                    "sample_id": sample_id,
                    "provider": "anemone",
                    "provider_sample_id": f"sample-{unique}",
                    "provider_project_id": f"project-{unique}",
                    "provider_run_id": f"run-{unique}",
                    "project_name": "Integration fixture",
                    "original_sample_label": f"sample-{unique}",
                    "sample_kind": "environmental",
                    "is_control": False,
                    "classification_basis": "metadata:sample_type",
                    "collection_date_utc": "2026-09-01",
                    "temporal_precision": "date",
                    "lat": 38.4,
                    "lon": 141.5,
                    "raw_metadata_json": "{}",
                    "anchor_event_id": None,
                    "source_row_numbers_json": "[2]",
                    **common,
                }
            ]
        ),
        "edna_assay": pd.DataFrame(
            [
                {
                    "assay_id": assay_id,
                    "sample_id": sample_id,
                    "target_gene": "12S",
                    "primer_set": "MiFish",
                    "sequencing_method": "Illumina",
                    "library_layout": "paired",
                    "instrument_model": "MiSeq",
                    "raw_metadata_json": "{}",
                    "source_row_numbers_json": "[2]",
                    **common,
                }
            ]
        ),
        "edna_detection": pd.DataFrame(
            [
                {
                    "detection_id": detection_id,
                    "assay_id": assay_id,
                    "assignment_method": "qcauto_target",
                    "sequence": "ACGT",
                    "sequence_sha256": _hash("7"),
                    "read_count": 10,
                    "copies_per_ml": None,
                    "taxonomy_json": "{}",
                    "source_row_number": 2,
                    **common,
                }
            ]
        ),
        "edna_internal_standard": pd.DataFrame(
            [
                {
                    "internal_standard_id": standard_id,
                    "assay_id": assay_id,
                    "standard_name": "standard-1",
                    "sequence": "ACGT",
                    "sequence_sha256": _hash("8"),
                    "read_count": 5,
                    "source_row_number": 2,
                    **common,
                }
            ]
        ),
        "edna_anchor_event": pd.DataFrame(columns=["event_id"]),
    }
    return frames, {
        "snapshot_id": snapshot_id,
        "sample_id": sample_id,
        "detection_id": detection_id,
    }


