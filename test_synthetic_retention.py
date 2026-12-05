import time
import uuid
from test_app import client


def test_expired_fictional_activity_is_deleted_and_cannot_be_replayed(monkeypatch):
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    monkeypatch.setenv('HISN_SYNTHETIC_RETENTION_DAYS', '1')
    def login(role):
        suffix = uuid.uuid4().hex
        data = {'email':f'{role}-{suffix}@example.com', 'password':f'test-{suffix}', 'role':role}
        assert client.post('/api/v1/auth/register', json=data).status_code == 201
        return {'Authorization':'Bearer ' + client.post('/api/v1/auth/login', json=data).json()['access_token']}
    parent, child = login('parent'), login('child')
    invite = client.post('/api/v1/pairing/invitations', headers=parent).json()
    client.post('/api/v1/pairing/redeem', headers=child, json={'token':invite['token']})
    client.post(f"/api/v1/pairing/{invite['invitation_id']}/approve", headers=parent)
    relation = client.get('/api/v1/family/children', headers=parent).json()[0]['relationship_id']
    device = client.post('/api/v1/devices/register', headers=child, json={'relationship_id':relation}).json()
    client.put('/api/v1/monitoring/preferences', headers=child, json={'device_id':device['device_id'], 'daily_usage':True})
    headers = {'Authorization':'Bearer ' + device['credential'], 'X-Cloud-Authorization':child['Authorization']}
    batch = {'batch_id':'synthetic-batch-1', 'day':'2020-01-01', 'minutes':42}
    assert client.post('/api/v1/usage/batches', headers=headers, json=batch).status_code == 200
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    from main import engine, SyntheticBatch
    with Session(engine) as session:
        row = session.scalar(select(SyntheticBatch).where(SyntheticBatch.device_id == device['device_id']))
        row.received_at = int(time.time()) - 2 * 86400
        session.commit()
    assert client.get('/api/v1/family/usage', headers=parent).json() == []
    assert client.post('/api/v1/usage/batches', headers=headers, json=batch).status_code == 409
    legacy = {'batch_id':'synthetic-batch-2', 'day':'2020-01-02', 'minutes':84}
    assert client.post('/api/v1/usage/batches', headers=headers, json=legacy).status_code == 200
    with Session(engine) as session:
        row = session.scalar(select(SyntheticBatch).where(SyntheticBatch.device_id == device['device_id']))
        row.received_at = None
        session.commit()
    assert [row['minutes'] for row in client.get('/api/v1/family/usage', headers=parent).json()] == [84]
    monkeypatch.setenv('VERCEL_ENV', 'preview')
    monkeypatch.setenv('HISN_SYNTHETIC_PREVIEW', '1')
    monkeypatch.setenv('HISN_PREVIEW_CLEANUP_TOKEN', 'x' * 40)
    path = '/api/v1/internal/retention'
    assert client.post(path).status_code == 401
    assert client.post(path, headers={'Authorization':'Bearer wrong'}).status_code == 401
    scheduler = {'Authorization':'Bearer ' + 'x' * 40}
    assert client.post(path, headers=scheduler).json()['unknown_timestamp_count'] == 1
    with Session(engine) as session:
        row = session.scalar(select(SyntheticBatch).where(SyntheticBatch.device_id == device['device_id']))
        row.received_at = int(time.time()) - 2 * 86400
        session.commit()
    assert client.post(path, headers=scheduler).json()['deleted'] == 1
    assert client.post(path, headers=scheduler).json()['deleted'] == 0
    assert client.post('/api/v1/usage/batches', headers=headers, json=legacy).status_code == 409
    monkeypatch.setenv('VERCEL_ENV', 'production')
    assert client.post(path, headers=scheduler).status_code == 404
    monkeypatch.setenv('HISN_SYNTHETIC_RETENTION_DAYS', '0')
    assert client.get('/api/v1/family/usage', headers=parent).status_code == 503
