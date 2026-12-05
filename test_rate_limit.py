from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import create_engine
from test_app import client


def test_persistent_limit_is_atomic_and_isolated(tmp_path):
    from main import Base, consume_rate_limit
    engine = create_engine('sqlite:///' + (tmp_path / 'rate.db').as_posix(), connect_args={'timeout': 10})
    Base.metadata.create_all(engine)
    with ThreadPoolExecutor(max_workers=8) as workers:
        accepted = list(workers.map(lambda _: consume_rate_limit(engine, 'login', 'client-a', 5, 60, now=120), range(12)))
    assert sum(accepted) == 5
    assert consume_rate_limit(engine, 'login', 'client-b', 5, 60, now=120)
    assert consume_rate_limit(engine, 'pairing', 'client-a', 5, 60, now=120)
    assert consume_rate_limit(engine, 'login', 'client-a', 5, 60, now=180)
    engine.dispose()


def test_sensitive_endpoints_reject_when_limit_exhausted(monkeypatch):
    import main
    monkeypatch.setattr(main, 'consume_rate_limit', lambda *args, **kwargs: False)
    paths = ['/api/v1/auth/register', '/api/v1/auth/login', '/api/v1/auth/refresh',
             '/api/v1/pairing/invitations', '/api/v1/pairing/redeem', '/api/v1/usage/batches']
    for path in paths:
        assert client.post(path, json={}).status_code == 429
