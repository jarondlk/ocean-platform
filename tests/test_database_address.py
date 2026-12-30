"""A plain PostgreSQL address keeps using psycopg2, the driver OCEAN installs."""
import json
import os
import subprocess
import sys

import pytest
from sqlalchemy import create_engine

import config
from api import v1_host
from config import with_postgres_driver
from tests.test_v1_host import SECRET, settings


@pytest.mark.parametrize('given,expected', [
    ('postgresql://user:a%2Fb%25@host:5432/ocean?host=%2Fcloudsql%2Fp%3Ar%3Ai',
     'postgresql+psycopg2://user:a%2Fb%25@host:5432/ocean?host=%2Fcloudsql%2Fp%3Ar%3Ai'),
    ('postgresql+psycopg2://user@host/ocean', 'postgresql+psycopg2://user@host/ocean'),
    ('postgresql+psycopg://user@host/ocean', 'postgresql+psycopg://user@host/ocean'),
    ('sqlite:///a.sqlite', 'sqlite:///a.sqlite'),
])
def test_only_a_plain_address_gets_the_driver(given, expected):
    assert with_postgres_driver(given) == expected


def test_a_plain_setting_opens_psycopg2():
    shown = subprocess.run(
        [sys.executable, '-c', 'from db.connection import get_engine; print(get_engine().dialect.driver)'],
        cwd=config.PROJECT_ROOT, env={**os.environ, 'DATABASE_URL': 'postgresql://unused:unused@127.0.0.1:1/unused'},
        capture_output=True, text=True, check=True)
    assert shown.stdout.strip() == 'psycopg2'


def test_the_v1_host_opens_a_plain_address_with_psycopg2(tmp_path, monkeypatch):
    chosen = settings()
    file = tmp_path / 'host.json'
    file.write_text(json.dumps(chosen.model_dump(mode='json')))
    monkeypatch.setenv('OCEAN_V1_HOST_CONFIG', str(file))
    monkeypatch.setenv('OCEAN_V1_INTERNAL_AUTH_SECRET', SECRET)
    monkeypatch.setenv('OCEAN_V1_DATABASE_URL', f'postgresql://ocean_v1_test:unused@localhost/{chosen.database_name}')
    drivers = []

    def opened(address, **options):
        drivers.append(create_engine(address, **options).dialect.driver)
        raise RuntimeError('far enough')

    monkeypatch.setattr(v1_host, 'create_engine', opened)
    with pytest.raises(v1_host.HostConfigurationError):
        v1_host.create_from_environment()
    assert drivers == ['psycopg2']
