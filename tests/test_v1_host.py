"""Independent authenticated API bootstrap, actual reads and closed execution."""
import time
import uuid

from fastapi.testclient import TestClient
import jwt
from pydantic import SecretStr, ValidationError
import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker

from api import v1_host
from api.auth import ROLE_PERMISSIONS
from api.v1_host import HostConfigurationError, V1HostSettings, V1ReadServices, create_host_app
from db.app_models import AppBase, AppUser

SECRET = 'independent-v1-host-test-secret-' * 2
READ_FLAGS = ('SHELL', 'CATALOGUE', 'CATALOGUE_BROWSER')


def settings(**changes):
    return V1HostSettings.model_validate({
        'version': 'ocean-v1-api-host-v1', 'project_id': 'ocean-v1-beta-test',
        'site_id': 'v1:ocean-v1-beta-test', 'revision': '1' * 40,
        'public_origin': 'https://beta.oceaninfobio.com', 'database_name': 'ocean_v1_beta',
        'backend_hosts': ('127.0.0.1:8000',), 'allowed_providers': ('oidc', 'google'),
        'internal_issuer': 'ocean-v1-frontend', 'internal_audience': 'ocean-v1-api', **changes})


def token(actor=None, **changes):
    now = int(time.time())
    claims = {'iss': 'ocean-v1-frontend', 'aud': 'ocean-v1-api', 'iat': now, 'exp': now + 60,
        'sub': str(actor.id) if actor else 'subject-1', 'email': actor.email if actor else 'owner@beta.invalid',
        'provider': actor.auth_provider if actor else 'oidc', 'email_verified': True, **changes}
    return jwt.encode(claims, SECRET, algorithm='HS256')


def headers(actor=None, **claims):
    return {'Authorization': 'Bearer ' + token(actor, **claims)}


def mark_test_schema(engine, revision='20261027_0021'):
    # SQLite here is an explicitly identified application/unit fixture, not an
    # assertion that Alembic migrated it; C27 retains real PG migration evidence.
    with engine.begin() as connection:
        connection.execute(text('CREATE TABLE alembic_version (version_num TEXT NOT NULL)'))
        connection.execute(text('INSERT INTO alembic_version VALUES (:revision)'), {'revision': revision})


@pytest.fixture
def independent(tmp_path, monkeypatch):
    monkeypatch.setenv('DEPLOYMENT_ENV', 'test')
    for name in READ_FLAGS:
        monkeypatch.setenv('ENABLE_V1_' + name, 'true')
    engine = create_engine('sqlite+pysqlite:///' + str(tmp_path / 'independent-v1.sqlite'))
    AppBase.metadata.create_all(engine)
    mark_test_schema(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    identity = uuid.uuid4()
    with factory.begin() as session:
        session.add(AppUser(id=identity, auth_subject='subject-1', auth_provider='oidc',
            email='owner@beta.invalid', display_name='Beta owner', role='researcher',
            account_type='internal', status='active'))
    yield engine, factory
    engine.dispose()


def app(factory, services=None):
    return create_host_app(settings=settings(), session_factory=factory,
        internal_secret=SecretStr(SECRET), services=services, _allow_test_sqlite=True)


def test_empty_host_auth_and_unavailable_catalogue_do_not_use_legacy_database(independent, monkeypatch):
    from db import connection
    engine, factory = independent
    def legacy_forbidden(*args, **kwargs):
        raise AssertionError('No ambient legacy connection may be used')
    monkeypatch.setattr(connection, 'get_engine', legacy_forbidden)
    monkeypatch.setattr(connection, 'get_session', legacy_forbidden)
    monkeypatch.setenv('AUTH_MODE', 'disabled')  # Must not bypass the new boundary.
    before = inspect(engine).get_table_names()
    with TestClient(app(factory), base_url='http://127.0.0.1:8000') as client:
        assert client.get('/health/live').json() == {'status': 'live', 'execution_enabled': False}
        assert client.get('/me').status_code == 401
        me = client.get('/me', headers=headers())
        assert me.status_code == 200
        assert me.json()['permissions'] == sorted(ROLE_PERMISSIONS['researcher'])
        runtime = client.get('/v1/runtime', headers=headers())
        assert runtime.status_code == 200, runtime.text
        assert runtime.json()['capabilities']['catalogue']['status'] == 'unavailable'
        assert runtime.json()['capabilities']['research']['status'] == 'unavailable'
        assert 'research_runs' not in runtime.json()
        assert me.headers['cache-control'] == 'no-store'
    assert inspect(engine).get_table_names() == before


@pytest.mark.parametrize('claims', [
    {'iss': 'ocean-platform-frontend'}, {'aud': 'ocean-platform-api'},
    {'aud': ['ocean-v1-api', 'ocean-platform-api']},
    {'provider': 'mock-credentials'}, {'email_verified': False}, {'email': None},
    {'sub': ''}, {'iat': True}, {'exp': 1}, {'exp': 'now+500'},
])
def test_identity_claims_fail_closed(independent, claims):
    _, factory = independent
    if claims.get('exp') == 'now+500':  # resolved at run time: a long CI run must not age it into validity
        claims = {'exp': int(time.time()) + 500}
    with TestClient(app(factory), base_url='http://127.0.0.1:8000') as client:
        assert client.get('/me', headers=headers(**claims)).status_code == 401


def test_current_role_suspension_and_email_are_resolved_on_every_request(independent):
    _, factory = independent
    with TestClient(app(factory), base_url='http://127.0.0.1:8000') as client:
        auth = headers()
        assert client.get('/me', headers=auth).json()['role'] == 'researcher'
        with factory.begin() as session:
            user = session.scalar(select(AppUser))
            user.role = 'viewer'
        assert client.get('/me', headers=auth).json()['role'] == 'viewer'
        assert client.post('/catalogue/overview', json={}, headers=auth).status_code == 403
        with factory.begin() as session:
            session.scalar(select(AppUser)).status = 'suspended'
        assert client.get('/me', headers=auth).status_code == 403
        with factory.begin() as session:
            user = session.scalar(select(AppUser))
            user.status = 'active'
            user.email = 'changed@beta.invalid'
        assert client.get('/me', headers=auth).status_code == 403


def test_unenrolled_identity_does_not_create_or_import_account(independent):
    _, factory = independent
    with TestClient(app(factory), base_url='http://127.0.0.1:8000') as client:
        assert client.get('/me', headers=headers(sub='other-subject')).status_code == 403
    with factory() as session:
        assert len(session.scalars(select(AppUser)).all()) == 1


@pytest.mark.parametrize('path', ['/research/runs/submit', '/research/runs/continue',
    '/research/answers/submit', '/research/experiments/approve', '/research/experiments/dispatch',
    '/research/investigations/create', '/admin/users', '/chat'])
def test_all_new_work_and_legacy_routes_are_closed(independent, path):
    _, factory = independent
    with TestClient(app(factory), base_url='http://127.0.0.1:8000') as client:
        result = client.post(path, json={}, headers=headers())
        assert result.status_code == 403
        assert result.json()['error']['code'] == 'readonly_stage'


def test_host_queries_duplicate_tokens_and_request_size_are_bounded(independent):
    _, factory = independent
    with TestClient(app(factory), base_url='http://127.0.0.1:8000') as client:
        assert client.get('/me', headers={**headers(), 'Host': 'oceaninfobio.com'}).status_code == 421
        assert client.get('/me?target=legacy', headers=headers()).status_code == 422
        assert client.get('/me', headers=[('Authorization', 'Bearer '+token()), ('Authorization', 'Bearer '+token())]).status_code == 401
        assert client.post('/catalogue/overview', content=b'x' * (v1_host.MAX_REQUEST_BYTES+1), headers=headers()).status_code == 413


def test_sqlite_test_injection_is_rejected_in_production(independent, monkeypatch):
    _, factory = independent
    monkeypatch.setenv('DEPLOYMENT_ENV', 'production')
    with pytest.raises(HostConfigurationError, match='explicit test environment'):
        app(factory)


def test_schema_readiness_never_creates_or_upgrades_a_database(tmp_path, monkeypatch):
    monkeypatch.setenv('DEPLOYMENT_ENV', 'test')
    engine = create_engine('sqlite+pysqlite:///' + str(tmp_path / 'blank.sqlite'))
    factory = sessionmaker(bind=engine)
    with pytest.raises(HostConfigurationError, match='schema is unavailable'):
        app(factory)
    assert inspect(engine).get_table_names() == []
    mark_test_schema(engine, '20261005_0016')
    with pytest.raises(HostConfigurationError, match='migration head'):
        app(factory)
    with engine.connect() as connection:
        assert connection.execute(text('SELECT version_num FROM alembic_version')).scalar_one() == '20261005_0016'
    with pytest.raises(HostConfigurationError, match='PostgreSQL'):
        create_host_app(settings=settings(), session_factory=factory, internal_secret=SecretStr(SECRET))
    engine.dispose()


@pytest.mark.parametrize('changes', [
    {'site_id': 'v1:legacy'}, {'project_id': 'data-infra-infobio'}, {'database_name': 'ocean_platform'},
    {'public_origin': 'https://legacy.oceaninfobio.com'}, {'public_origin': 'https://oceaninfobio.com.evil.invalid'}, {'backend_hosts': ('*',)},
    {'allowed_providers': ('mock-credentials',)}, {'internal_issuer': 'ocean-platform-frontend'},
])
def test_configuration_rejects_legacy_implicit_or_mock_targets(changes):
    with pytest.raises(ValidationError):
        settings(**changes)


def test_dev_site_configuration_is_accepted():
    dev = settings(public_origin='https://dev.oceaninfobio.com', database_name='ocean_v1_dev')
    assert (dev.public_origin, dev.database_name) == ('https://dev.oceaninfobio.com', 'ocean_v1_dev')


def test_production_factory_requires_only_explicit_prefixed_inputs(tmp_path, monkeypatch):
    monkeypatch.delenv('OCEAN_V1_HOST_CONFIG', raising=False)
    monkeypatch.setenv('DATABASE_URL', 'postgresql://legacy:credentialSentinel@localhost/ocean_platform')
    with pytest.raises(HostConfigurationError) as error:
        v1_host.create_from_environment()
    assert 'credentialSentinel' not in str(error.value)
    cfg = tmp_path / 'host.json'
    cfg.write_text(settings().model_dump_json())
    monkeypatch.setenv('OCEAN_V1_HOST_CONFIG', str(cfg))
    monkeypatch.setenv('OCEAN_V1_DATABASE_URL', 'postgresql://legacy:credentialSentinel@localhost/ocean_platform')
    monkeypatch.setenv('OCEAN_V1_INTERNAL_AUTH_SECRET', SECRET)
    calls = []
    monkeypatch.setattr(v1_host, 'create_engine', lambda *a, **kw: calls.append(a))
    with pytest.raises(HostConfigurationError) as error:
        v1_host.create_from_environment()
    assert not calls and 'credentialSentinel' not in str(error.value)
    cfg.write_text('{"version":"one","version":"two"}')
    with pytest.raises(HostConfigurationError):
        v1_host.create_from_environment()


def test_service_bundle_requires_typed_bound_catalogue_services():
    with pytest.raises(HostConfigurationError, match='typed v1'):
        V1ReadServices(catalogue_service=object()).validate()
    with pytest.raises(HostConfigurationError, match='typed v1'):
        V1ReadServices(catalogue_browser=object()).validate()
    V1ReadServices().validate()

def test_configured_empty_production_catalogue_through_authenticated_host(independent, tmp_path, monkeypatch):
    import json
    from api import v1_catalogue_host
    from schema.catalogue_adapter_fixtures import adapter_scope
    _, factory = independent
    project = v1_catalogue_host.PROJECT
    host_settings = settings(project_id=project, site_id='v1:' + project)
    source = tmp_path / 'catalogue.json'
    source.write_text(json.dumps({'version': v1_catalogue_host.VERSION,
        'project_id': project, 'site_id': 'v1:' + project,
        'revision': 'beta-empty-registry-v1', 'snapshots': []}))
    source.chmod(0o444)
    load = v1_catalogue_host.load_empty_catalogue
    # Only this explicit test-mode fixture relaxes the production root owner.
    monkeypatch.setattr(v1_catalogue_host, 'load_empty_catalogue',
        lambda *a, **kw: load(*a, **kw, _allow_test_owner=True))
    services = v1_host.catalogue_services_from_environment(host_settings, SecretStr(SECRET),
        {'OCEAN_V1_CATALOGUE_CONFIG': str(source)})
    hosted = create_host_app(settings=host_settings, session_factory=factory,
        internal_secret=SecretStr(SECRET), services=services, _allow_test_sqlite=True)
    scope = adapter_scope('ctd').model_dump(mode='json')
    with TestClient(hosted, base_url='http://127.0.0.1:8000') as client:
        auth = headers()
        assert client.post('/catalogue/snapshots', json={'scope': scope}).status_code == 401
        runtime = client.get('/v1/runtime', headers=auth)
        assert runtime.status_code == 200
        assert runtime.json()['capabilities']['catalogue']['status'] == 'ready'
        assert runtime.json()['capabilities']['research']['status'] == 'unavailable'
        result = client.post('/catalogue/snapshots', json={'scope': scope}, headers=auth)
        assert result.status_code == 200, result.text
        assert result.json()['snapshots'] == [] and result.json()['total'] == 0
        assert result.json()['latest_snapshot_id'] is None
        unknown = client.post('/catalogue/overview',
            json={'scope': scope, 'snapshot_id': 'a' * 64}, headers=auth)
        assert unknown.status_code == 404
        assert client.post('/research/investigations/create', json={}, headers=auth).status_code == 403
        source.chmod(0o644)
        assert client.post('/catalogue/snapshots', json={'scope': scope}, headers=auth).status_code == 503
        with factory.begin() as session:
            session.scalar(select(AppUser)).status = 'suspended'
        assert client.post('/catalogue/snapshots', json={'scope': scope}, headers=auth).status_code == 403


def test_absent_catalogue_authority_retains_unavailable_host(monkeypatch):
    from api import v1_catalogue_host
    def forbidden(*args, **kwargs):
        raise AssertionError('No catalogue may be discovered without explicit configuration')
    monkeypatch.setattr(v1_catalogue_host, 'load_empty_catalogue', forbidden)
    assert v1_host.catalogue_services_from_environment(settings(), SecretStr(SECRET), {}) is None
