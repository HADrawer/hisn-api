from fastapi.testclient import TestClient
from app import app

client = TestClient(app)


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
