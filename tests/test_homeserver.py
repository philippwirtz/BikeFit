"""Home-server settings: data directory, launcher defaults, access protection, health check."""
import base64
import importlib
import os

import pytest
from fastapi.testclient import TestClient

from src import config


def _basic(user, password):
    return {'Authorization': 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode()}


def test_defaults_without_env(monkeypatch):
    for var in ('BIKEFIT_DATA_DIR', 'BIKEFIT_HOST', 'BIKEFIT_PORT', 'BIKEFIT_USER', 'BIKEFIT_PASSWORD'):
        monkeypatch.delenv(var, raising=False)
    assert config.data_dir() == os.path.join(config.ROOT, 'output')
    assert config.host() == '127.0.0.1' and config.port() == 8501
    assert config.credentials() is None


def test_env_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv('BIKEFIT_DATA_DIR', str(tmp_path))
    monkeypatch.setenv('BIKEFIT_HOST', '0.0.0.0')
    monkeypatch.setenv('BIKEFIT_PORT', '9000')
    monkeypatch.setenv('BIKEFIT_PASSWORD', 'pässwort')
    assert config.data_dir() == str(tmp_path)
    assert config.host() == '0.0.0.0' and config.port() == 9000
    assert config.credentials() == ('bikefit', 'pässwort')
    monkeypatch.setenv('BIKEFIT_PORT', 'nope')
    assert config.port() == 8501


def test_data_dir_moves_every_store(monkeypatch, tmp_path):
    monkeypatch.setenv('BIKEFIT_DATA_DIR', str(tmp_path))
    from src import setups, validation
    from src.web import app as web
    try:
        for mod in (validation, setups, web):
            importlib.reload(mod)
        assert web.SESSIONS_DIR == str(tmp_path / 'sessions')
        assert setups.SETUPS_DIR == str(tmp_path / 'setups')
        assert validation.STUDIES_DIR == str(tmp_path / 'studies')
    finally:
        monkeypatch.delenv('BIKEFIT_DATA_DIR')
        for mod in (validation, setups, web):
            importlib.reload(mod)


@pytest.fixture
def client():
    from src.web import app as web
    return TestClient(web.app)


def test_open_without_password(client, monkeypatch):
    monkeypatch.delenv('BIKEFIT_PASSWORD', raising=False)
    assert client.get('/').status_code == 200
    assert client.get('/api/health').json()['status'] == 'ok'


def test_password_protects_everything_but_health(client, monkeypatch):
    monkeypatch.setenv('BIKEFIT_PASSWORD', 'pässwort')
    monkeypatch.setenv('BIKEFIT_USER', 'philipp')
    denied = client.get('/')
    assert denied.status_code == 401 and 'Basic' in denied.headers['www-authenticate']
    assert client.get('/api/riders').status_code == 401
    assert client.get('/static/js/app.js').status_code == 401
    assert client.get('/', headers=_basic('philipp', 'falsch')).status_code == 401
    assert client.get('/', headers=_basic('bikefit', 'pässwort')).status_code == 401
    assert client.get('/', headers={'Authorization': 'Basic %%%'}).status_code == 401
    assert client.get('/', headers=_basic('philipp', 'pässwort')).status_code == 200
    assert client.get('/api/health').status_code == 200
