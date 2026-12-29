"""The beta API entry accepts the live database and the dev database, never a mix of the two."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location('beta_entry', Path(__file__).parents[1] / 'deploy/gcp/beta/api/entry.py')
entry = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(entry)
REVISION = 'a' * 40
SOCKET = '/cloudsql/ocean-v1-beta-20261101:asia-northeast1:ocean-v1-beta-sql'


def env(database, user, **changes):
    return {'DEPLOYMENT_ENV': 'production', 'OCEAN_V1_PROJECT_ID': entry.PROJECT,
            'OCEAN_V1_SQL_CONNECTION_NAME': SOCKET.removeprefix('/cloudsql/'), 'OCEAN_V1_DATABASE_USER': user,
            'OCEAN_V1_DATABASE_URL': f'postgresql+psycopg2://{user}:pw@/{database}?host={SOCKET}', **changes}


@pytest.fixture
def packaged(tmp_path, monkeypatch):
    monkeypatch.setattr(entry, 'ROOT', tmp_path)
    (tmp_path / 'source-manifest.json').write_text(json.dumps(
        {'version': 'ocean-v1-beta-api-context-v1', 'project_id': entry.PROJECT, 'revision': REVISION}))

    def host(database):
        path = tmp_path / (database + '.json')
        path.write_text(json.dumps({'revision': REVISION, 'project_id': entry.PROJECT, 'database_name': database}))
        return str(path)
    return host


@pytest.mark.parametrize('database', ['ocean_v1_beta', 'ocean_v1_dev'])
def test_serving_accepts_each_site_with_its_own_settings(packaged, database):
    values = env(database, 'ocean_v1_serving', OCEAN_V1_HOST_CONFIG=packaged(database))
    entry.validate_environment(values)
    entry.validate_serving_source(values)


@pytest.mark.parametrize('settings, database', [('ocean_v1_dev', 'ocean_v1_beta'), ('ocean_v1_beta', 'ocean_v1_dev'),
                                                ('ocean_platform', 'ocean_platform')])
def test_serving_rejects_settings_for_another_database(packaged, settings, database):
    with pytest.raises(entry.EntryError):
        values = env(database, 'ocean_v1_serving', OCEAN_V1_HOST_CONFIG=packaged(settings))
        entry.validate_environment(values)
        entry.validate_serving_source(values)


@pytest.mark.parametrize('database, user', [('ocean_v1_beta', 'ocean_v1_migrator'), ('ocean_v1_dev', 'ocean_v1_dev_migrator')])
def test_migration_runs_only_with_the_matching_migrator(database, user, monkeypatch):
    monkeypatch.delitem(sys.modules, 'config', raising=False)  # the operator refuses a process that already loaded app config
    entry.migrate(env(database, user), confirm_project=entry.PROJECT, confirm_database=database, check_only=True)


@pytest.mark.parametrize('database, user, confirm', [
    ('ocean_v1_dev', 'ocean_v1_migrator', 'ocean_v1_dev'), ('ocean_v1_beta', 'ocean_v1_dev_migrator', 'ocean_v1_beta'),
    ('ocean_v1_dev', 'ocean_v1_dev_migrator', 'ocean_v1_beta'), ('ocean_v1_beta', 'ocean_v1_migrator', 'ocean_v1_dev'),
])
def test_migration_rejects_mixed_targets(database, user, confirm, monkeypatch):
    monkeypatch.delitem(sys.modules, 'config', raising=False)
    with pytest.raises(entry.EntryError):
        entry.migrate(env(database, user), confirm_project=entry.PROJECT, confirm_database=confirm, check_only=True)


def test_serving_starts_the_api_in_the_same_process(packaged, monkeypatch):
    uvicorn = pytest.importorskip('uvicorn')
    calls = []
    monkeypatch.setattr(uvicorn, 'run', lambda *args, **options: calls.append((args, options)))
    monkeypatch.setattr(entry.os, 'environ', env('ocean_v1_beta', 'ocean_v1_serving', OCEAN_V1_HOST_CONFIG=packaged('ocean_v1_beta')))
    assert entry.main(['serve']) == 0
    assert calls == [(('api.v1_host:create_from_environment',), {'factory': True, 'host': '127.0.0.1', 'port': 8000,
                      'workers': 1, 'proxy_headers': False, 'access_log': False})]
    monkeypatch.setitem(entry.os.environ, 'OCEAN_V1_HOST_CONFIG', packaged('ocean_v1_dev'))
    assert entry.main(['serve']) == 2 and len(calls) == 1
