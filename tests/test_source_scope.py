"""Source selections constrain retrieval candidates and SQL filters."""
from itertools import product

import pytest
from pydantic import ValidationError

from retrieval.source_scope import EvidenceScope, FAMILIES, document_matches, scope_sql


def scope(*enabled):
    return {'version': 1, 'sources': {family: {'enabled': family in enabled, 'filters': {}} for family in FAMILIES}}


@pytest.mark.parametrize('bits', list(product((False, True), repeat=4)))
def test_all_sixteen_subsets_constrain_documents_and_sql(bits):
    selected = [family for family, bit in zip(FAMILIES, bits) if bit]
    envelope = EvidenceScope.model_validate(scope(*selected)).canonical()
    assert {family for family in FAMILIES if document_matches({'source_type': family}, envelope)} == set(selected)
    statement, params = scope_sql(envelope)
    assert {value for key, value in params.items() if key.endswith('_family')} == set(selected)
    if not selected:
        assert statement == 'FALSE'


def test_source_filters_are_independent():
    envelope = scope('ctd', 'metagenome', 'remote_sensing', 'edna_metabarcoding')
    envelope['sources']['ctd']['filters'] = {'bay': 'O', 'station': 's1', 'time_to': '2026-01-01'}
    envelope['sources']['metagenome']['filters'] = {'bay': 'I'}
    envelope['sources']['remote_sensing']['filters'] = {'lat_min': 0, 'lon_max': 0}
    envelope['sources']['edna_metabarcoding']['filters'] = {'provider_project_id': 'p', 'is_control': False}
    documents = [
        {'doc_id': 'bad', 'source_type': 'ctd', 'bay': 'I', 'station': 's1', 'time': '2026-01-01'},
        {'doc_id': 'c', 'source_type': 'ctd', 'bay': 'O', 'station': 's1', 'time': '2026-01-01T23:00:00Z'},
        {'doc_id': 'm', 'source_type': 'metagenome', 'bay': 'I'},
        {'doc_id': 's', 'source_type': 'remote_sensing', 'lat': 0, 'lon': 0},
        {'doc_id': 'e', 'source_type': 'edna_metabarcoding', 'provider_project_id': 'p', 'is_control': False},
        {'doc_id': 'unknown', 'source_type': 'edna_metabarcoding', 'provider_project_id': 'p', 'is_control': None},
    ]
    assert {row['doc_id'] for row in documents if document_matches(row, envelope)} == {'c', 'm', 's', 'e'}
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
        EvidenceScope.model_validate(envelope)


def test_sql_values_bound_and_taxon_exact_canonical():
    envelope = scope('edna_metabarcoding')
    envelope['sources']['edna_metabarcoding']['filters'] = {'taxon': "a'; DROP TABLE x; --"}
    sql, params = scope_sql(envelope)
    assert 'DROP' not in sql and 'EXISTS' in sql and 'detection.active IS TRUE' in sql
    assert params['scope_0_taxon'] == "a'; DROP TABLE x; --"


def test_unknown_coordinates_never_match_a_bounded_area():
    envelope = scope('remote_sensing')
    envelope['sources']['remote_sensing']['filters']['lat_min'] = 0
    assert not document_matches({'source_type': 'remote_sensing', 'lat': float('nan')}, envelope)


def test_dataset_filter_keeps_documents_without_a_dataset_and_reaches_sql():
    envelope = scope('remote_sensing')
    envelope['sources']['remote_sensing']['filters'] = {'dataset_id': 'current-sst'}
    assert document_matches({'source_type': 'remote_sensing'}, envelope)
    sql, params = scope_sql(envelope, alias='rd')
    assert 'metadata_json' in sql and 'current-sst' in params.values()
