"""Source selections constrain retrieval candidates and SQL filters."""
from itertools import product

import pytest
from pydantic import ValidationError

from api.schemas import ChatRequest
from orchestration.evidence_scope import context_matches_source_scope
from retrieval.local_retriever import LocalRetriever
from retrieval.source_scope import EvidenceScope, FAMILIES, document_matches, scope_sql


def scope(*enabled):
    return {'version': 1, 'sources': {family: {'enabled': family in enabled, 'filters': {}} for family in FAMILIES}}


@pytest.mark.parametrize('bits', list(product((False, True), repeat=4)))
def test_all_sixteen_subsets_constrain_local_candidates_and_sql(bits):
    selected = [family for family, bit in zip(FAMILIES, bits) if bit]
    envelope = EvidenceScope.model_validate(scope(*selected)).canonical()
    retriever = LocalRetriever()
    retriever.documents = [{'doc_id': family, 'source_type': family, 'text': 'temperature'} for family in FAMILIES]
    retriever.bm25.fit([row['text'] for row in retriever.documents])
    results = retriever.search('temperature', k=25, evidence_scope=envelope, vector_weight=0, fts_weight=1)
    assert {row['source_type'] for row in results} == set(selected)
    statement, params = scope_sql(envelope)
    assert {value for key, value in params.items() if key.endswith('_family')} == set(selected)
    if not selected:
        assert statement == 'FALSE'


def test_source_filters_are_independent_and_applied_before_top_k():
    envelope = scope('ctd', 'metagenome', 'remote_sensing', 'edna_metabarcoding')
    envelope['sources']['ctd']['filters'] = {'bay': 'O', 'station': 's1', 'time_to': '2026-01-01'}
    envelope['sources']['metagenome']['filters'] = {'bay': 'I'}
    envelope['sources']['remote_sensing']['filters'] = {'lat_min': 0, 'lon_max': 0}
    envelope['sources']['edna_metabarcoding']['filters'] = {'provider_project_id': 'p', 'is_control': False}
    documents = [
        {'doc_id': 'bad', 'source_type': 'ctd', 'bay': 'I', 'station': 's1', 'time': '2026-01-01', 'text': 'temperature '*100},
        {'doc_id': 'c', 'source_type': 'ctd', 'bay': 'O', 'station': 's1', 'time': '2026-01-01T23:00:00Z', 'text': 'temperature'},
        {'doc_id': 'm', 'source_type': 'metagenome', 'bay': 'I', 'text': 'temperature'},
        {'doc_id': 's', 'source_type': 'remote_sensing', 'lat': 0, 'lon': 0, 'text': 'temperature'},
        {'doc_id': 'e', 'source_type': 'edna_metabarcoding', 'provider_project_id': 'p', 'is_control': False, 'text': 'temperature'},
        {'doc_id': 'unknown', 'source_type': 'edna_metabarcoding', 'provider_project_id': 'p', 'is_control': None, 'text': 'temperature'},
    ]
    local = LocalRetriever()
    local.documents = documents
    local.bm25.fit([row['text'] for row in documents])
    rows = local.search('temperature', evidence_scope=envelope, k=1, vector_weight=0, fts_weight=1)
    assert rows[0]['doc_id'] != 'bad' and rows[0]['rank_sources'] == {'fts': 1}
    assert {row['doc_id'] for row in local.search('temperature', evidence_scope=envelope, k=25, vector_weight=0, fts_weight=1)} == {'c', 'm', 's', 'e'}
    statement, params = scope_sql(envelope, alias='rd', sample_ids=['e'], assignment_methods=['qcauto_target'])
    assert ' OR ' in statement and 'rd.station = :scope_0_station' in statement
    assert params['scope_2_lat_min'] == 0 and params['scope_3_is_control'] is False
    assert statement.count('allowed_sample_id') == 1


@pytest.mark.parametrize('mutate', [
    lambda s: s.update(version=2), lambda s: s.update(version=True),
    lambda s: s['sources'].pop('ctd'), lambda s: s['sources']['ctd'].update(enabled='false'),
    lambda s: s['sources']['remote_sensing']['filters'].update(bay='O'),
    lambda s: s['sources']['ctd']['filters'].update(provider='anemone'),
    lambda s: s['sources']['ctd']['filters'].update(time_from='2026-02-30'),
    lambda s: s['sources']['ctd']['filters'].update(time_from='2026-02-01', time_to='2026-01-01'),
    lambda s: s['sources']['edna_metabarcoding']['filters'].update(lat_min=5, lat_max=0),
    lambda s: s['sources']['edna_metabarcoding']['filters'].update(sample_kind='environmental', is_control=True),
])
def test_invalid_scope_never_silently_broadens(mutate):
    envelope = scope(*FAMILIES)
    mutate(envelope)
    with pytest.raises(ValidationError):
        ChatRequest(query='temperature', evidence_scope=envelope)


def test_new_legacy_mixing_unknown_keys_and_aliases():
    with pytest.raises(ValidationError):
        ChatRequest(query='temperature', evidence_scope=scope('ctd'), bay='O')
    with pytest.raises(ValidationError):
        ChatRequest(query='temperature', source_types=['ctd'])
    assert ChatRequest(query='temperature', source_type='SST').source_type == 'remote_sensing'
    with pytest.raises(ValidationError):
        ChatRequest(query='temperature', source_type='invented')


def test_sql_values_bound_and_taxon_exact_canonical():
    envelope = scope('edna_metabarcoding')
    envelope['sources']['edna_metabarcoding']['filters'] = {'taxon': "a'; DROP TABLE x; --"}
    sql, params = scope_sql(envelope)
    assert 'DROP' not in sql and 'EXISTS' in sql and 'detection.active IS TRUE' in sql
    assert params['scope_0_taxon'] == "a'; DROP TABLE x; --"


def test_derived_context_requires_whole_coverage_and_containment():
    envelope = scope('ctd')
    envelope['sources']['ctd']['filters'] = {'time_from': '2026-01-10', 'time_to': '2026-01-20'}
    document = {'id': 'derived', 'covered_source_types': ['ctd'], 'metadata': {'time_from': '2026-01-01', 'time_to': '2026-01-15'}}
    assert not context_matches_source_scope(document, envelope)
    document['metadata']['time_from'] = '2026-01-11'
    assert context_matches_source_scope(document, envelope)
    document['covered_source_types'].append('metagenome')
    assert not context_matches_source_scope(document, envelope)
    assert not context_matches_source_scope({'text': 'unknown coverage'}, envelope)
    assert context_matches_source_scope({'text': 'legacy all'}, scope(*FAMILIES))
    envelope = scope('remote_sensing')
    envelope['sources']['remote_sensing']['filters']['lat_min'] = 0
    assert not document_matches({'source_type': 'remote_sensing', 'lat': float('nan')}, envelope)


