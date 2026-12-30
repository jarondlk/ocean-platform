"""Offline regression reference; synthetic assay metadata is not sample evidence."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

import config
from preprocessing.edna_analysis import taxon_key
from preprocessing.edna_taxonomy import (
    SOURCE_RANKS,
    deepest_resolved_assignment,
    detection_assignment,
    resolved_lineage,
    resolved_name,
)


REFERENCE = Path(__file__).parent / "fixtures/anemone/community_qc3nn_target.tsv"
REFERENCE_SHA256 = "e9923f5b0251ec30d61c6b22347c0b0040d6aec4f444e83f0e67975a61defb16"


def reference_rows():
    with REFERENCE.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def test_reference_identity_schema_and_assignment_resolution():
    assert hashlib.sha256(REFERENCE.read_bytes()).hexdigest() == REFERENCE_SHA256
    rows = reference_rows()
    assert list(rows[0]) == json.loads(config.ANEMONE_CONTRACT_PATH.read_text())["tables"]["community"]["columns"]
    assert list(SOURCE_RANKS) == list(rows[0])[1:-3]
    assert len(rows) == len({row["sequence"] for row in rows}) == 56
    assert sum(int(row["nreads"]) for row in rows) == 38260
    assert Counter(deepest_resolved_assignment(row)[1] for row in rows) == {
        "species": 37, "genus": 18, "family": 1,
    }
    assert deepest_resolved_assignment(rows[0]) == ("Tridentiger trigonocephalus", "species")
    assert deepest_resolved_assignment(rows[4]) == ("Acanthopagrus", "genus")
    assert deepest_resolved_assignment(rows[27]) == ("Stichaeidae", "family")


@pytest.mark.parametrize("value", [
    None, float("nan"), pd.NA, "", " NA ", "N/A", "NULL", "NaN", "unidentified",
    " unidentified Acanthopagrus ", "UNIDENTIFIED\tStichaeidae", "unknown fish",
    "unassigned", "Unclassified Metazoa",
])
def test_missing_and_placeholder_names_are_unresolved(value):
    assert resolved_name(value) is None


def test_placeholder_context_is_not_promoted_and_names_are_not_reclassified():
    assert deepest_resolved_assignment({"species": "unidentified Acanthopagrus"}) == (None, None)
    assert resolved_name("Unknownium example") == "Unknownium example"
    assert resolved_name("  Scomber japonicus  ") == "Scomber japonicus"
    # Real lower-rank labels remain available; populated cells alone are not proof.
    assert deepest_resolved_assignment({"species": "Fish example", "subspecies": "Fish example minor"}) == ("Fish example minor", "subspecies")
    assert deepest_resolved_assignment({"family": "Gobiidae", "subfamily": "Gobionellinae"}) == ("Gobionellinae", "subfamily")
    assert deepest_resolved_assignment({"genus": "Scomber", "species": "Scomber", "isolate": "Scomber"}) == ("Scomber", "genus")
    assert "species" not in resolved_lineage({"genus": "Scomber", "species": "Scomber"})


def test_unresolved_ancestor_wording_does_not_split_a_resolved_taxon():
    a = {"family": "unknown", "genus": "Scomber", "species": "Scomber japonicus"}
    b = {**a, "family": "unidentified Scombridae"}
    assert taxon_key(a, "species") == taxon_key(b, "species")


def test_retrieval_assignment_supports_sparse_rows_without_overriding_source():
    row = {"genus": "Scomber", "species": "unidentified Scomber",
           "assigned_taxon_name": "Scomber japonicus", "assigned_taxon_rank": "species"}
    assert detection_assignment(row) == ("Scomber", "genus")
    assert detection_assignment({"assigned_taxon_name": "Scomber japonicus", "assigned_taxon_rank": "species"}) == ("Scomber japonicus", "species")
    assert detection_assignment({**row, "taxonomy_json": '{"family": "Scombridae"}'}) == ("Scombridae", "family")
