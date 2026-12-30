"""Saved assistant chats are private to each account and follow it between devices."""
import json
from pathlib import Path
import re
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text

from db.app_models import AppUser
from tests.test_v1_host import app, headers, independent  # noqa: F401  (fixture)

BASE = '/research/assistant/chats/'


@pytest.fixture
def client(independent, tmp_path, monkeypatch):  # noqa: F811
    data = tmp_path / 'assistant'
    data.mkdir()
    (data / 'edna_samples.parquet').write_bytes(b'')
    monkeypatch.setenv('OCEAN_ASSISTANT_DATA', str(data))
    engine, factory = independent
    with factory.begin() as session:
        session.add(AppUser(id=uuid.uuid4(), auth_subject='subject-2', auth_provider='oidc',
            email='other@beta.invalid', display_name='Other', role='researcher',
            account_type='internal', status='active'))
    with TestClient(app(factory), base_url='http://127.0.0.1:8000') as test_client:
        yield test_client, engine


def chat(id='cabc123', updated=10, **changes):
    return {'id': id, 'title': 'Fish in Miyagi', 'archived': False, 'created': 1, 'updated': updated,
        'messages': [{'role': 'user', 'text': 'Which fish?'},
                     {'role': 'assistant', 'text': 'Mostly sardines.', 'status': 'done',
                      'tools': [{'name': 'edna_species', 'args': {'site': 'Miyagi'}}],
                      'sources': [{'name': 'ANEMONE', 'url': None}]}], **changes}


def post(client, name, body=None, **claims):
    return client.post(BASE + name, json={} if body is None else body, headers=headers(**claims))


def test_a_saved_chat_lists_and_opens_on_another_device(client):
    client, _ = client
    assert post(client, 'list').json() == {'chats': []}
    saved = post(client, 'save', chat())
    assert saved.status_code == 200, saved.text
    first = saved.json()['chat'].pop('version')
    assert saved.json()['saved'] is True and len(first) == 16
    assert {k: v for k, v in saved.json()['chat'].items() if k != 'version'} == {'id': 'cabc123',
        'title': 'Fish in Miyagi', 'archived': False, 'created': 1, 'updated': 10}
    assert [c['id'] for c in post(client, 'list').json()['chats']] == ['cabc123']
    opened = post(client, 'get', {'id': 'cabc123'}).json()['chat']
    assert opened['messages'] == chat()['messages']
    assert post(client, 'save', chat(updated=20, archived=True, title='Renamed')).json()['saved'] is True
    listed = post(client, 'list').json()['chats'][0]
    assert listed.pop('version') != first
    assert listed == {'id': 'cabc123', 'title': 'Renamed', 'archived': True, 'created': 1, 'updated': 20}


def test_an_older_copy_never_overwrites_newer_messages(client):
    client, _ = client
    post(client, 'save', chat(updated=50, title='Newer'))
    stale = post(client, 'save', chat(updated=40, title='Older'))
    assert stale.status_code == 200 and stale.json()['saved'] is False
    assert stale.json()['chat']['title'] == 'Newer'


def test_chats_are_private_to_each_account(client):
    client, _ = client
    post(client, 'save', chat())
    assert post(client, 'list', sub='subject-2', email='other@beta.invalid').json() == {'chats': []}
    assert post(client, 'get', {'id': 'cabc123'}, sub='subject-2', email='other@beta.invalid').status_code == 404
    assert post(client, 'delete', {'id': 'cabc123'}, sub='subject-2', email='other@beta.invalid').json() == {'deleted': False}
    # The other account's save with the same id makes its own chat, not a change to this one.
    post(client, 'save', chat(updated=99, title='Theirs'), sub='subject-2', email='other@beta.invalid')
    assert post(client, 'get', {'id': 'cabc123'}).json()['chat']['title'] == 'Fish in Miyagi'
    assert post(client, 'delete', {'id': 'cabc123'}).json() == {'deleted': True}
    assert post(client, 'list').json() == {'chats': []}
    assert post(client, 'list', sub='subject-2', email='other@beta.invalid').json()['chats'][0]['title'] == 'Theirs'


@pytest.mark.parametrize('body', [
    chat(id='../x'), chat(id='C' * 3), chat(user_id='someone'), chat(messages=[{'role': 'system', 'text': 'x'}]),
    chat(messages=[{'role': 'user', 'text': 'x', 'status': 'streaming'}]), chat(updated=-1),
    chat(messages=[{'role': 'user', 'text': 'x'}] * 61), {'id': 'cabc123'},
])
def test_malformed_chats_are_refused(client, body):
    client, _ = client
    assert post(client, 'save', body).status_code == 422


def test_list_accepts_no_fields_and_too_long_chats_are_refused(client):
    client, _ = client
    assert post(client, 'list', {'user_id': 'x'}).status_code == 422
    long = [{'role': 'user', 'text': 'x' * 60000}] * 11
    assert post(client, 'save', chat(messages=long)).status_code == 413


def test_the_number_of_saved_chats_is_bounded(client, monkeypatch):
    from api import chat_store_routes
    client, _ = client
    monkeypatch.setattr(chat_store_routes, 'MAX_CHATS', 2)
    assert post(client, 'save', chat(id='ca1')).json()['saved']
    assert post(client, 'save', chat(id='ca2')).json()['saved']
    assert post(client, 'save', chat(id='ca3')).status_code == 409
    assert post(client, 'save', chat(id='ca2', updated=11)).json()['saved']


def test_missing_table_reports_unavailable_without_failing_the_host(client):
    client, engine = client
    with engine.begin() as connection:
        connection.execute(text('DROP TABLE assistant_chat'))
    response = post(client, 'list')
    assert response.status_code == 503 and response.json()['error']['code'] == 'chats_unavailable'


def test_viewers_without_chat_permission_cannot_use_saved_chats(client):
    from sqlalchemy import select
    client, engine = client
    from sqlalchemy.orm import Session
    with Session(engine) as session, session.begin():
        session.scalar(select(AppUser).where(AppUser.auth_subject == 'subject-1')).role = 'viewer'
    assert post(client, 'list').status_code == 403


FIGURES = [
    {'kind': 'share', 'by': 'year', 'taxon': 'Engraulis japonicus',
     'columns': [{'key': '2020', 'samples': 4, 'detected': 1}, {'key': '2021', 'samples': 2, 'detected': 2}]},
    {'kind': 'map', 'taxon': None, 'points': [{'label': 'Asamushi', 'lat': 40.9, 'lon': 140.86, 'samples': 3}]},
    {'kind': 'sst', 'area': 'Mutsu Bay', 'by': 'month', 'points': [{'period': '2020-06', 'mean_c': 18.2}]},
]


def with_figures(figures):
    body = chat()
    body['messages'][1] = {**body['messages'][1], 'figures': figures}
    return body


def test_charts_and_maps_are_saved_with_the_answer(client):
    client, _ = client
    assert post(client, 'save', with_figures(FIGURES)).status_code == 200
    opened = post(client, 'get', {'id': 'cabc123'}).json()['chat']
    assert opened['messages'][1]['figures'] == FIGURES


@pytest.mark.parametrize('figure', [
    {'kind': 'Table', 'rows': []}, {'rows': []}, {'kind': 7}, 'table',  # no kind a release could have
    {'kind': 'ctd', 'by': 'depth'}, {'kind': 'compare'},  # known, but only inside a person's own chart
    {'kind': 'own', 'dataset': 'Mine', 'figure': {'kind': 'own', 'dataset': 'Mine', 'figure': {'kind': 'later'}}},
    {'kind': 'own', 'dataset': 'Mine', 'figure': {'kind': 'later'}, 'extra': 1},
    {'kind': 'later', 'x': 'x' * 30_001},
    {**FIGURES[0], 'columns': [{'key': '2020', 'samples': -1, 'detected': 0}]},
    {**FIGURES[1], 'points': [{'label': 'x', 'lat': 91, 'lon': 0, 'samples': 1}]},
    {**FIGURES[2], 'points': [{'period': 'June', 'mean_c': 18}]},
    {**FIGURES[0], 'note': '<b>model text</b>'},
])
def test_malformed_figures_are_refused(client, figure):
    client, _ = client
    assert post(client, 'save', with_figures([figure])).status_code == 422
    assert post(client, 'save', with_figures(FIGURES * 2)).status_code == 422


def test_charts_of_a_newer_release_are_kept_as_they_are(client):
    client, _ = client
    later = [{'kind': 'heatmap2', 'title': 'A', 'cells': [[1, None, 2.5], {'deep': ['ア']}]}, {'kind': 'own', 'dataset': 'Mine', 'figure': {'kind': 'later', 'x': 1}}, FIGURES[0]]
    version = post(client, 'save', with_figures(later)).json()['chat']['version']
    opened = post(client, 'get', {'id': 'cabc123'}).json()['chat']
    assert opened['messages'][1]['figures'] == later and opened['format'] == 1
    # A change made here, such as a new name, sends them back unchanged.
    assert post(client, 'save', {**with_figures(opened['messages'][1]['figures']), 'title': 'Renamed', 'base': version}).json()['saved'] is True
    assert post(client, 'get', {'id': 'cabc123'}).json()['chat']['messages'][1]['figures'] == later


def test_every_chart_the_answers_can_hold_has_a_known_kind():
    """A kind missing here would be kept unread, and drawn by nobody."""
    from api import chat_store_routes as routes
    page = (Path(__file__).parents[1] / 'frontend-v1/src/answer-figures.ts').read_text()
    kinds = re.search(r'const KINDS = (\[[^\]]*\])', page).group(1)
    assert tuple(json.loads(kinds)) == routes.KINDS
    assert set(re.findall(r'Figure = \{ kind: "(\w+)"', page)) == set(routes.KINDS)


def test_a_save_based_on_the_stored_version_applies_whatever_the_clocks_say(client):
    client, _ = client
    version = post(client, 'save', chat(updated=50)).json()['chat']['version']
    # This device's clock is behind, but its copy came from the stored version: it is applied.
    later = post(client, 'save', chat(updated=40, title='From a slow clock', base=version)).json()
    assert later['saved'] is True and later['chat']['title'] == 'From a slow clock'
    assert later['chat']['version'] != version
    assert post(client, 'get', {'id': 'cabc123'}).json()['chat']['version'] == later['chat']['version']


def test_a_save_based_on_an_older_version_is_a_conflict_and_changes_nothing(client):
    client, _ = client
    version = post(client, 'save', chat(updated=10)).json()['chat']['version']
    current = post(client, 'save', chat(updated=20, title='Elsewhere', base=version)).json()['chat']
    # A second device still holds the first version, even with a later clock.
    stale = post(client, 'save', chat(updated=99, title='Here', base=version))
    assert stale.status_code == 200
    assert stale.json() == {'saved': False, 'conflict': True, 'chat': current}
    assert post(client, 'get', {'id': 'cabc123'}).json()['chat']['title'] == 'Elsewhere'


def test_a_based_save_of_a_chat_the_account_does_not_have_is_kept(client):
    client, _ = client
    saved = post(client, 'save', chat(base='0123456789abcdef')).json()
    assert saved['saved'] is True and 'conflict' not in saved


@pytest.mark.parametrize('base', ['', 'ABCDEF0123456789', '0123', 'x' * 16])
def test_a_malformed_base_is_refused(client, base):
    client, _ = client
    assert post(client, 'save', chat(base=base)).status_code == 422


def store_as(engine, chat_id, messages_json):
    with engine.begin() as connection:
        connection.execute(text('UPDATE assistant_chat SET messages_json = :m WHERE chat_id = :c'), {'m': messages_json, 'c': chat_id})


def test_chats_say_which_format_they_are_in_and_are_still_stored_as_a_plain_list(client):
    client, engine = client
    assert post(client, 'save', chat(format=1)).json()['saved'] is True
    opened = post(client, 'get', {'id': 'cabc123'}).json()['chat']
    assert opened['format'] == 1 and opened['messages'] == chat()['messages']
    with engine.connect() as connection:  # an API rolled back to an earlier release still opens it
        assert connection.execute(text('SELECT messages_json FROM assistant_chat')).scalar_one().startswith('[')


def test_a_chat_in_a_newer_format_opens_and_an_older_page_never_replaces_it(client):
    client, engine = client
    post(client, 'save', chat())
    newer = '{"format":2,"messages":[{"role":"user","text":"Which fish?","new":true}]}'
    store_as(engine, 'cabc123', newer)
    opened = post(client, 'get', {'id': 'cabc123'}).json()['chat']
    assert opened['format'] == 2 and opened['messages'] == [{'role': 'user', 'text': 'Which fish?', 'new': True}]
    # Refused whether or not the page knows the current version, and however recent its clock.
    for body in (chat(updated=99), chat(updated=99, base=opened['version'])):
        answer = post(client, 'save', body).json()
        assert answer['saved'] is False and answer['conflict'] is True and answer['chat']['version'] == opened['version']
    assert post(client, 'get', {'id': 'cabc123'}).json()['chat'] == opened
    assert post(client, 'delete', {'id': 'cabc123'}).json() == {'deleted': True}


@pytest.mark.parametrize('value', [0, 2, 'x'])
def test_a_format_this_api_does_not_know_is_refused(client, value):
    client, _ = client
    assert post(client, 'save', chat(format=value)).status_code == 422


def test_a_title_keeps_no_control_characters(client):
    client, _ = client
    saved = post(client, 'save', chat(title='Fish\x00in\nMiyagi'))
    assert saved.status_code == 200 and saved.json()['chat']['title'] == 'Fish in Miyagi'
