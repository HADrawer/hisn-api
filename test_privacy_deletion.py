import uuid

from test_app import client


def test_deleted_device_cannot_restore_old_queued_fixture(monkeypatch):
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    def login(role):
        suffix = uuid.uuid4().hex
        data = {'email': f'{role}-{suffix}@example.com', 'password':f'test-{suffix}', 'role':role}
        assert client.post('/api/v1/auth/register', json=data).status_code == 201
        return {'Authorization':'Bearer ' + client.post('/api/v1/auth/login', json=data).json()['access_token']}
    parent, child, stranger, other_parent = login('parent'), login('child'), login('child'), login('parent')
    invite = client.post('/api/v1/pairing/invitations', headers=parent).json()
    assert client.post('/api/v1/pairing/redeem', headers=child, json={'token':invite['token']}).status_code == 200
    assert client.post(f"/api/v1/pairing/{invite['invitation_id']}/approve", headers=parent).status_code == 200
    rel = client.get('/api/v1/family/children', headers=parent).json()[0]['relationship_id']
    device = client.post('/api/v1/devices/register', headers=child, json={'relationship_id':rel}).json()
    headers = {'Authorization':'Bearer ' + device['credential'], 'X-Cloud-Authorization':child['Authorization']}
    batch = {'batch_id':'synthetic-batch-1', 'day':'2020-01-01', 'minutes':42}
    assert client.put('/api/v1/monitoring/preferences', headers=child, json={'device_id':device['device_id'], 'daily_usage':True}).status_code == 200
    assert client.post('/api/v1/usage/batches', headers=headers, json=batch).status_code == 200
    summary = client.get(f'/api/v1/family/children/{rel}/analysis', headers=parent)
    assert summary.status_code == 200
    assert summary.json()['status'] == 'insufficient_data'
    assert summary.json()['synthetic'] is True
    assert client.get(f'/api/v1/family/children/{rel}/analysis', headers=stranger).status_code == 403
    assert client.get(f'/api/v1/family/children/{rel}/analysis', headers=other_parent).status_code == 404
    path = '/api/v1/devices/' + device['device_id']
    assert client.delete(path, headers=stranger).status_code == 404
    assert client.delete(path, headers=child).status_code == 200
    assert client.delete(path, headers=child).status_code == 200
    assert client.get('/api/v1/family/usage', headers=parent).json() == []
    assert client.post('/api/v1/usage/batches', headers=headers, json=batch).status_code in (401, 403)
    assert client.post(path + '/renew', headers=child).status_code == 404
    from main import engine, PrivacyAuditEvent
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    with Session(engine) as session:
        events = session.scalars(select(PrivacyAuditEvent).where(PrivacyAuditEvent.relationship_id == rel)).all()
        assert [e.event for e in events] == ['device_removed']
