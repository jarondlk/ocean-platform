"""Every question the guided builder can write must be one the server accepts."""
from pathlib import Path
import re

import pytest

from orchestration.research_controller_replay import controller_fingerprint
from orchestration.research_controller_scope import resolve_scope
from orchestration.research_evidence_projection import SUPPORTED_CONTROLLER_FINGERPRINTS
from tests.test_research_controller_scope import DATASET, frozen

SOURCE = (Path(__file__).parents[1] / "frontend-v1/src/guided-questions.ts").read_text()
TEMPLATES = dict(re.findall(r"""\{ id: "([a-z-]+)", families: \[[^\]]+\], template: '([^']+)'""", SOURCE))
COUNT = re.search(r'COUNT_DATASETS = "([^"]+)"', SOURCE)[1]
EXPECTED = {
    "describe": ("find_exact_id", None),
    "coverage": ("coverage_dataset", None),
    "sst-count": ("registered_operation", "c11.count"),
    "sst-summary": ("registered_operation", "c11.summary"),
}


def test_every_builder_topic_is_covered():
    assert set(TEMPLATES) == set(EXPECTED) and len(TEMPLATES) == SOURCE.count("template: '")


@pytest.mark.parametrize("topic", EXPECTED)
def test_server_reads_the_exact_builder_question(topic):
    intent, operation = EXPECTED[topic]
    result = resolve_scope(frozen(), TEMPLATES[topic].replace("{id}", DATASET))
    assert (result.status, result.intent, result.target_id) == ("ready", intent, DATASET)
    assert result.requested_facts[0].get("operation_id") == operation


def test_server_reads_the_dataset_count_question():
    result = resolve_scope(frozen(), COUNT)
    assert (result.status, result.intent) == ("ready", "count_datasets")


def test_evidence_from_the_current_controller_is_supported():
    """A controller change makes all new evidence unreadable until it is reviewed."""
    assert controller_fingerprint() in SUPPORTED_CONTROLLER_FINGERPRINTS
