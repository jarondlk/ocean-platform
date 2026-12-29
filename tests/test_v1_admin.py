"""People administration on the v1 host: invitations, first sign-in, roles and the activity log."""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.exc import ProgrammingError

from api import v1_admin_routes
from db.app_models import AppUser, AuditEvent, UserDataset, UserDatasetFile, UserInvitation
from tests import test_v1_host
from tests.test_v1_host import app, headers

independent = test_v1_host.independent  # shared pytest fixture

URL = 'http://127.0.0.1:8000'


def make_admin(factory):
    with factory.begin() as session:
        session.execute(update(AppUser).values(role='admin'))
        return session.scalar(select(AppUser.id))


def post(client, path, body=None, **claims):
    return client.post(path, json=body or {}, headers=headers(**claims))


def test_only_administrators_reach_people_administration(independent):
    _, factory = independent
    with TestClient(app(factory), base_url=URL) as client:
        assert post(client, '/admin/users/list').status_code == 403
        runtime = client.get('/v1/runtime', headers=headers()).json()
        assert runtime['capabilities']['administration']['status'] == 'forbidden'
        make_admin(factory)
        listed = post(client, '/admin/users/list').json()
        assert [u['email'] for u in listed['users']] == ['owner@beta.invalid'] and listed['invitations'] == []
        assert listed['self_id'] == listed['users'][0]['id']
        assert client.get('/v1/runtime', headers=headers()).json()['capabilities']['administration']['status'] == 'ready'
        assert client.get('/admin/users/list', headers=headers()).status_code == 403  # GET stays closed
        assert post(client, '/admin/users/list', {'x': 1}).status_code == 422


def test_administrators_see_how_much_a_person_stores_and_nothing_else(independent):
    _, factory = independent
    me = make_admin(factory)
    now = datetime.now(timezone.utc)
    with factory.begin() as session:
        other = AppUser(auth_provider='oidc', auth_subject='s-none', email='none@beta.invalid', role='researcher', account_type='internal', status='active')
        session.add(other)
        for number in ('a', 'b'):
            session.add(UserDataset(user_id=me, dataset_id=number * 32, name='Secret bay', kind='edna', status='ready', created_at=now, updated_at=now))
        session.flush()
        for role, size in (('samples', 1000), ('detections', 500), ('satellite', 70)):
            session.add(UserDatasetFile(user_id=me, dataset_id='a' * 32, version=1, role=role, filename='secret.csv', size_bytes=size, sha256='0' * 64, content_gzip=b'x', uploaded_at=now))
    with TestClient(app(factory), base_url=URL) as client:
        answer = post(client, '/admin/users/list')
        assert {u['email']: u['own_data'] for u in answer.json()['users']} == {
            'owner@beta.invalid': {'datasets': 2, 'bytes': 1500}, 'none@beta.invalid': {'datasets': 0, 'bytes': 0}}
        assert 'ecret' not in answer.text


def test_an_invitation_becomes_an_account_at_first_sign_in(independent):
    _, factory = independent
    make_admin(factory)
    with TestClient(app(factory), base_url=URL) as client:
        assert post(client, '/me', sub='new', email='guest@beta.invalid').status_code in {403, 405}
        assert client.get('/me', headers=headers(sub='new', email='guest@beta.invalid')).status_code == 403
        created = post(client, '/admin/invitations/create', {'email': ' Guest@Beta.invalid ', 'role': 'viewer', 'expires_in_days': 7})
        assert created.status_code == 200
        invitation = created.json()['invitation']
        assert invitation['email'] == 'guest@beta.invalid' and invitation['status'] == 'pending' and invitation['account_type'] == 'internal'
        me = client.get('/me', headers=headers(sub='google-sub', provider='google', email='guest@beta.invalid', name='Guest'))
        assert me.status_code == 200 and me.json()['role'] == 'viewer' and me.json()['display_name'] == 'Guest'
        # The same address from another Google account is not let in twice.
        assert client.get('/me', headers=headers(sub='other', provider='google', email='guest@beta.invalid')).status_code == 403
        listed = post(client, '/admin/users/list').json()
        assert {i['status'] for i in listed['invitations']} == {'accepted'}
        assert len(listed['users']) == 2
        assert post(client, '/admin/invitations/create', {'email': 'guest@beta.invalid'}).json()['error']['code'] == 'already_member'
        assert post(client, '/admin/invitations/revoke', {'id': invitation['id']}).json()['error']['code'] == 'already_accepted'
        actions = [e['action'] for e in post(client, '/admin/users/activity').json()['events']]
        assert actions == ['auth.invitation_accepted', 'admin.invitation_created']


def test_revoked_and_expired_invitations_do_not_let_anyone_in(independent):
    _, factory = independent
    make_admin(factory)
    with TestClient(app(factory), base_url=URL) as client:
        revoked = post(client, '/admin/invitations/create', {'email': 'a@beta.invalid'}).json()['invitation']
        assert post(client, '/admin/invitations/revoke', {'id': revoked['id']}).json()['invitation']['status'] == 'revoked'
        assert client.get('/me', headers=headers(sub='a', email='a@beta.invalid')).status_code == 403
        post(client, '/admin/invitations/create', {'email': 'b@beta.invalid'})
        with factory.begin() as session:
            session.execute(update(UserInvitation).where(UserInvitation.email == 'b@beta.invalid')
                            .values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
        assert client.get('/me', headers=headers(sub='b', email='b@beta.invalid')).status_code == 403
        statuses = {i['email']: i['status'] for i in post(client, '/admin/users/list').json()['invitations']}
        assert statuses == {'a@beta.invalid': 'revoked', 'b@beta.invalid': 'expired'}
        # Inviting again renews it.
        assert post(client, '/admin/invitations/create', {'email': 'a@beta.invalid', 'role': 'admin'}).json()['invitation']['status'] == 'pending'
        assert post(client, '/admin/invitations/create', {'email': 'not-an-email'}).status_code == 422
        assert post(client, '/admin/invitations/create', {'email': 'c@beta.invalid', 'role': 'owner'}).status_code == 422
        assert post(client, '/admin/invitations/create', {'email': 'c@beta.invalid', 'expires_in_days': 365}).status_code == 422
        assert post(client, '/admin/invitations/revoke', {'id': str(uuid.uuid4())}).status_code == 404


def test_roles_and_suspension_keep_an_administrator(independent):
    _, factory = independent
    me = make_admin(factory)
    other = uuid.uuid4()
    with factory.begin() as session:
        session.add(AppUser(id=other, auth_subject='s2', auth_provider='oidc', email='two@beta.invalid',
                            role='researcher', account_type='internal', status='active'))
    with TestClient(app(factory), base_url=URL) as client:
        assert post(client, '/admin/users/update', {'id': str(me), 'role': 'viewer'}).json()['error']['code'] == 'self_change_denied'
        assert post(client, '/admin/users/update', {'id': str(me), 'status': 'suspended'}).status_code == 409
        assert post(client, '/admin/users/update', {'id': str(other)}).status_code == 422
        assert post(client, '/admin/users/update', {'id': str(other), 'status': 'suspended'}).json()['user']['status'] == 'suspended'
        assert client.get('/me', headers=headers(sub='s2', email='two@beta.invalid')).status_code == 403
        assert post(client, '/admin/users/update', {'id': str(other), 'status': 'active', 'role': 'admin'}).json()['user']['role'] == 'admin'
        assert client.get('/me', headers=headers(sub='s2', email='two@beta.invalid')).json()['role'] == 'admin'
        # Now the other administrator may demote this one, but not the last one standing.
        assert post(client, '/admin/users/update', {'id': str(me), 'role': 'viewer'}, sub='s2', email='two@beta.invalid').status_code == 200
        with factory.begin() as session:
            session.execute(update(AppUser).where(AppUser.id == other).values(status='active'))
        events = post(client, '/admin/users/activity', sub='s2', email='two@beta.invalid').json()['events']
        assert events[0]['changes'] == {'role': {'from': 'admin', 'to': 'viewer'}} and events[0]['actor'] == 'two@beta.invalid'
        assert post(client, '/admin/users/update', {'id': str(uuid.uuid4()), 'role': 'viewer'}, sub='s2', email='two@beta.invalid').status_code == 404


def test_the_last_active_administrator_cannot_be_removed():
    target = uuid.uuid4()

    class Actor:
        id = uuid.uuid4()

    class Session:
        def __init__(self):
            self.user, self.added = AppUser(id=target, email='x@beta.invalid', role='admin', status='active'), []
        def get(self, model, key): return self.user
        def flush(self): pass
        def scalar(self, query): return 0  # nobody else active
        def scalars(self, query):
            self.locked = query._for_update_arg is not None
            return self
        def all(self): return []
        def add(self, item): self.added.append(item)

    session = Session()
    try:
        v1_admin_routes.update_user(session, Actor(), v1_admin_routes.UpdateUser(id=target, role='viewer'))
    except v1_admin_routes.AdminError as exc:
        assert exc.code == 'last_admin' and session.locked
    else:
        raise AssertionError('expected last_admin')


def test_missing_database_grants_report_unavailable_and_let_nobody_new_in(independent, monkeypatch):
    _, factory = independent
    make_admin(factory)

    class Denied(Exception):
        pgcode = '42501'

    def denied(*args, **kwargs):
        raise ProgrammingError('SELECT', {}, Denied('permission denied for table user_invitation'))

    monkeypatch.setattr(v1_admin_routes, 'list_people', denied)
    monkeypatch.setattr(v1_admin_routes, 'OPERATIONS', {**v1_admin_routes.OPERATIONS,
        '/admin/users/list': (v1_admin_routes.Empty, denied, False)})
    monkeypatch.setattr(v1_admin_routes, 'accept_invitation', denied)
    with TestClient(app(factory), base_url=URL) as client:
        result = post(client, '/admin/users/list')
        assert result.status_code == 503 and result.json()['error']['code'] == 'admin_unavailable'
        assert client.get('/me', headers=headers(sub='new', email='guest@beta.invalid')).status_code == 403
        assert client.get('/me', headers=headers()).status_code == 200
    with factory() as session:
        assert session.scalars(select(AuditEvent)).all() == []


def test_sign_in_time_and_name_are_recorded_at_most_every_15_minutes(independent):
    _, factory = independent
    with factory.begin() as session:
        session.execute(update(AppUser).values(display_name=None, last_login_at=None))
    with TestClient(app(factory), base_url=URL) as client:
        assert client.get('/me', headers=headers(name='Owner Name')).status_code == 200
        with factory() as session:
            first = session.scalar(select(AppUser))
            assert first.last_login_at is not None and first.display_name == 'Owner Name'
        assert client.get('/me', headers=headers(name='Other')).status_code == 200
        with factory() as session:
            again = session.scalar(select(AppUser))
            assert again.last_login_at == first.last_login_at and again.display_name == 'Owner Name'
        with factory.begin() as session:
            session.execute(update(AppUser).values(last_login_at=datetime.now(timezone.utc) - timedelta(minutes=16)))
        client.get('/me', headers=headers())
        with factory() as session:
            last = session.scalar(select(AppUser)).last_login_at
            assert datetime.now(timezone.utc) - (last if last.tzinfo else last.replace(tzinfo=timezone.utc)) < timedelta(minutes=1)


def test_only_administrators_read_the_system_evaluation(independent, tmp_path, monkeypatch):
    import json as _json
    from api import v1_evaluation_routes

    _, factory = independent
    results = tmp_path / 'eval.json'
    monkeypatch.setenv('OCEAN_EVALUATION_RESULTS', str(results))
    with TestClient(app(factory), base_url=URL) as client:
        assert post(client, '/admin/evaluation/latest').status_code == 403
        make_admin(factory)
        assert post(client, '/admin/evaluation/latest').json() == {'available': False}
        results.write_text(_json.dumps({'schema': 'something-else'}))
        assert post(client, '/admin/evaluation/latest').json() == {'available': False}
        results.write_text(_json.dumps({'schema': v1_evaluation_routes.SCHEMA, 'summary': {'primary': {}}}))
        body = post(client, '/admin/evaluation/latest').json()
        assert body['available'] is True and body['summary'] == {'primary': {}}
        results.write_text('{broken')
        assert post(client, '/admin/evaluation/latest').status_code == 503
        assert client.get('/admin/evaluation/latest', headers=headers()).status_code == 403
