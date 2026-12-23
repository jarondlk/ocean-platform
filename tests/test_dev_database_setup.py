"""Dev database setup: the operator targets one database and its own roles; dev credentials and jobs never touch the live ones."""
import base64
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


operator = load('dev_operator', 'deploy/gcp/beta/operator/operator.py')
credentials = load('dev_credentials', 'deploy/gcp-v1/dev-environment/prepare_dev_credentials.py')
jobs = load('dev_jobs', 'deploy/gcp-v1/dev-environment/render_dev_jobs.py')


@pytest.fixture(autouse=True)
def live_target():
    yield
    operator.select_target('ocean_v1_beta')


def test_operator_targets_each_database_with_its_own_roles():
    assert (operator.DATABASE, operator.ROLES) == ('ocean_v1_beta', ('ocean_v1_migrator', 'ocean_v1_serving'))
    operator.select_target('ocean_v1_dev')
    assert (operator.DATABASE, operator.ROLES, operator.PROBE_ROLE) == (
        'ocean_v1_dev', ('ocean_v1_dev_migrator', 'ocean_v1_dev_serving'), 'ocean_v1_dev_setup_probe')
    with pytest.raises(operator.OperatorError):
        operator.select_target('ocean_platform')


def test_operator_refuses_an_unknown_database_before_any_connection(capsys):
    code = operator.main(['readback', '--confirm-project', operator.PROJECT, '--confirm-database', 'ocean_platform',
                          '--confirm-source', 'a' * 40, '--confirm-operator', 'a' * 40])
    report = json.loads(capsys.readouterr().out)
    assert code != 0 and report['state'].startswith('failed') and 'result' not in report


def test_owner_invitation_is_dev_only():
    with pytest.raises(operator.OperatorError, match='only for the dev database'):
        operator.invite_owner(object(), {'OCEAN_V1_OWNER_EMAIL': 'a@example.org'})


@pytest.mark.parametrize('path', ['migrations/versions/20261202_0022_assistant_chats.py',
                                  'migrations/versions/20261203_0023_admin_grants.py',
                                  'migrations/versions/20261223_0024_user_datasets.py'])
def test_migrations_grant_to_the_serving_role_of_the_database_being_migrated(path):
    migration = load('migration', path)
    sql = migration._grant_if_role('GRANT SELECT ON TABLE app_user TO %I')
    assert "WHEN 'ocean_v1_dev' THEN 'ocean_v1_dev_serving' ELSE 'ocean_v1_serving'" in sql
    assert "format('GRANT SELECT ON TABLE app_user TO %I', r)" in sql


class FakeSecrets:
    """Secret Manager and Cloud SQL as the dev credentials script sees them."""

    def __init__(self, live_value):
        self.live_value, self.secrets, self.versions, self.calls = live_value, {}, {}, []

    def request(self, method, url, body=None):
        self.calls.append((method, url))
        sm = credentials.SM + 'projects/' + credentials.NUMBER + '/secrets'
        if url == credentials.RM:
            return {'projectId': credentials.PROJECT, 'projectNumber': credentials.NUMBER, 'lifecycleState': 'ACTIVE'}
        if url.endswith('instances/' + credentials.INSTANCE):
            return {}
        if url.endswith('/databases/ocean_v1_dev'):
            return {'instance': credentials.INSTANCE, 'name': 'ocean_v1_dev'}
        if url.endswith(credentials.LIVE_BOOTSTRAP + '/versions/latest:access'):
            return {'payload': {'data': base64.b64encode(self.live_value.encode()).decode()}}
        if method == 'POST' and '?secretId=' in url:
            self.secrets[url.split('=')[-1]] = body
            return {}
        name = url.removeprefix(sm + '/')
        if method == 'POST' and name.endswith(':addVersion'):
            secret = name.removesuffix(':addVersion')
            self.versions[secret] = base64.b64decode(body['payload']['data']).decode()
            return {'name': f'projects/{credentials.NUMBER}/secrets/{secret}/versions/1', 'state': 'ENABLED'}
        if name.endswith('/versions?pageSize=1'):
            return {'versions': [1]} if name.split('/')[0] in self.versions else {}
        if name in self.secrets:
            return {'replication': credentials.REPLICATION}
        raise credentials.ApiError(404)


def test_dev_credentials_reuse_the_postgres_password_and_never_change_it(monkeypatch):
    monkeypatch.setattr(credentials, 'check_sql', lambda document: None)
    api = FakeSecrets('postgresql+psycopg2://postgres:' + 'P' * 64 + '@127.0.0.1:5432/ocean_v1_beta')
    record = {'created_containers': [], 'secret_versions': {}}
    credentials.install(api, record, lambda: None)
    assert record['state'] == 'credentials_installed' and set(record['secret_versions']) == set(credentials.IDS)
    values = api.versions
    assert values['ocean-v1-dev-bootstrap-database'] == 'postgresql+psycopg2://postgres:' + 'P' * 64 + '@127.0.0.1:5432/ocean_v1_dev'
    assert values['ocean-v1-dev-migrator-database'].startswith('postgresql+psycopg2://ocean_v1_dev_migrator:')
    assert values['ocean-v1-dev-serving-database'].startswith('postgresql+psycopg2://ocean_v1_dev_serving:')
    assert values['ocean-v1-dev-migrator-database'].endswith(':' + values['ocean-v1-dev-migrator-password'] + '@127.0.0.1:5432/ocean_v1_dev')
    assert len({values[k] for k in ('ocean-v1-dev-auth', 'ocean-v1-dev-internal', 'ocean-v1-dev-migrator-password', 'ocean-v1-dev-serving-password')}) == 4
    live_secrets = {url for _, url in api.calls if '/secrets/ocean-v1-beta-' in url}
    assert live_secrets == {credentials.SM + credentials.secret_name(credentials.LIVE_BOOTSTRAP) + '/versions/latest:access'}
    assert not any('/users' in url for _, url in api.calls)  # the postgres password is never set
    assert not any(method == 'POST' and 'ocean-v1-beta-' in url for method, url in api.calls)


def test_dev_credentials_never_overwrite_and_refuse_an_unexpected_live_secret(monkeypatch):
    monkeypatch.setattr(credentials, 'check_sql', lambda document: None)
    api = FakeSecrets('postgresql+psycopg2://postgres:' + 'P' * 64 + '@127.0.0.1:5432/ocean_v1_beta')
    credentials.install(api, {'created_containers': [], 'secret_versions': {}}, lambda: None)
    with pytest.raises(credentials.SetupError, match='never overwrites'):
        credentials.install(api, {'created_containers': [], 'secret_versions': {}}, lambda: None)
    other = FakeSecrets('postgresql+psycopg2://someone:' + 'P' * 64 + '@127.0.0.1:5432/ocean_v1_beta')
    with pytest.raises(credentials.SetupError, match='expected form'):
        credentials.install(other, {'created_containers': [], 'secret_versions': {}}, lambda: None)


IMAGE = 'asia-northeast1-docker.pkg.dev/ocean-v1-beta-20261101/ocean-v1-beta/operator@sha256:' + 'c' * 64
RECEIPT = {'version': 'dev-private-credentials-execution-v1', 'state': 'credentials_installed',
           'project_id': 'ocean-v1-beta-20261101', 'database': 'ocean_v1_dev',
           'secret_versions': {s: {'name': f'projects/534831104543/secrets/{s}/versions/2'} for s in jobs.SECRETS}}


def test_dev_jobs_run_each_stage_against_the_dev_database_only():
    rendered = jobs.render(image=IMAGE, receipt=RECEIPT, source='a' * 40, operator='b' * 40, owner_email=' Owner@Example.org ')
    assert list(rendered) == ['ocean-v1-dev-db-' + s for s in jobs.STAGES]
    assert 'readback' not in jobs.STAGES
    for name, body in rendered.items():
        spec = body['template']['template']
        operator_container = spec['containers'][0]
        assert operator_container['args'][:5] == [name.removeprefix('ocean-v1-dev-db-'), '--confirm-project',
                                                 'ocean-v1-beta-20261101', '--confirm-database', 'ocean_v1_dev']
        secrets = [e['valueSource']['secretKeyRef'] for e in operator_container['env'] if 'valueSource' in e]
        assert secrets and all(s['secret'].startswith('ocean-v1-dev-') and s['version'] == '2' for s in secrets)
        emails = [e['value'] for e in operator_container['env'] if e['name'] == 'OCEAN_V1_OWNER_EMAIL']
        assert emails == (['owner@example.org'] if name.endswith('invite-owner') else [])
        assert spec['serviceAccount'].startswith('ocean-v1-beta-db-bootstrap@' if name.endswith(('normalize-owner', 'bootstrap'))
                                                 else 'ocean-v1-beta-db-migrator@')
    bootstrap = {e['name'] for e in rendered['ocean-v1-dev-db-bootstrap']['template']['template']['containers'][0]['env']}
    assert {'OCEAN_V1_MIGRATOR_PASSWORD', 'OCEAN_V1_SERVING_PASSWORD'} <= bootstrap


@pytest.mark.parametrize('change', [{'state': 'in_progress'}, {'database': 'ocean_v1_beta'}, {'secret_versions': {}}])
def test_dev_jobs_need_a_completed_dev_receipt(change):
    with pytest.raises(ValueError):
        jobs.render(image=IMAGE, receipt={**RECEIPT, **change}, source='a' * 40, operator='b' * 40, owner_email='a@b.org')
