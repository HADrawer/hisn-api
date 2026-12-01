from fastapi.testclient import TestClient
from app import app

client = TestClient(app)


def test_synthetic_preview_requires_all_explicit_safety_gates():
    from app import synthetic_preview_config
    base = {'VERCEL_ENV':'preview', 'HISN_SYNTHETIC_PREVIEW':'1',
            'HISN_PREVIEW_DATABASE_URL':'postgresql://test:secret@ep-fixture.us-east-1.aws.neon.tech/test?sslmode=require',
            'HISN_PREVIEW_BRANCH_ID':'br-fixture', 'SECRET_KEY':'x' * 40}
    assert synthetic_preview_config(base) is not None
    for key, value in [('VERCEL_ENV','production'), ('HISN_SYNTHETIC_PREVIEW','0'),
                       ('HISN_PREVIEW_BRANCH_ID',''), ('SECRET_KEY','short'),
                       ('HISN_PREVIEW_DATABASE_URL','sqlite:///local.db'),
                       ('HISN_PREVIEW_DATABASE_URL','postgresql://test:secret@example.com/test')]:
        assert synthetic_preview_config({**base, key:value}) is None


def test_preview_routes_fail_closed_when_branch_cannot_be_verified():
    import os
    import subprocess
    import sys
    environment = {**os.environ, 'VERCEL_ENV':'preview', 'HISN_SYNTHETIC_PREVIEW':'1',
                   'HISN_PREVIEW_DATABASE_URL':'postgresql://test:secret@ep-fixture.us-east-1.aws.neon.tech/test?sslmode=require',
                   'HISN_PREVIEW_BRANCH_ID':'br-fixture', 'SECRET_KEY':'x' * 40}
    script = '''
from fastapi.testclient import TestClient
import app
def unavailable(): raise RuntimeError('not available')
app._preview_engine.connect = unavailable
client = TestClient(app.app)
assert client.post('/api/v1/auth/login', json={}).status_code == 503
assert client.post('/auth/register', json={}).status_code == 404
assert client.get('/health').json()['child_data_enabled'] is False
'''
    result = subprocess.run([sys.executable, '-c', script], env=environment, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_public_gateway_blocks_unfinished_routes():
    assert client.get('/health').json()['child_data_enabled'] is False
    for path in ['/auth/register', '/auth/login', '/api/v1/auth/login',
                 '/api/v1/usage/batches', '/children', '/docs', '/openapi.json']:
        assert client.post(path).status_code in (404, 405)
    assert client.get('/children').status_code == 404
    assert client.get('/docs').status_code == 404


def test_readiness_rejects_sqlite_and_hides_errors(monkeypatch):
    monkeypatch.setenv('DATABASE_URL', 'sqlite:///./test.db')
    response = client.get('/ready')
    assert response.status_code == 503
    assert response.json() == {'detail': 'Service is not ready'}


def test_readiness_checks_postgres_without_disclosing_url(monkeypatch):
    class Connection:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, query): assert str(query) == 'SELECT 1'
    class Engine:
        def connect(self): return Connection()
        def dispose(self): pass
    monkeypatch.setenv('DATABASE_URL', 'postgresql://example:secret@localhost/test')
    monkeypatch.setattr('app.create_engine', lambda url, **kwargs: Engine())
    response = client.get('/ready')
    assert response.status_code == 200
    assert response.json() == {'status': 'ready', 'database': 'postgresql', 'child_data_enabled': False}
