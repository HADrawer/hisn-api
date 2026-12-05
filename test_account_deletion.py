import uuid
from test_app import client


def test_child_account_deletion_revokes_sessions_and_removes_fictional_activity(monkeypatch):
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    def login(role):
        suffix = uuid.uuid4().hex
        data = {'email':f'{role}-{suffix}@example.com', 'password':f'test-{suffix}', 'role':role}
        assert client.post('/api/v1/auth/register', json=data).status_code == 201
        tokens = client.post('/api/v1/auth/login', json=data).json()
        return data, tokens, {'Authorization':'Bearer ' + tokens['access_token']}
    _, _, parent = login('parent')
    child_data, child_tokens, child = login('child')
    _, _, stranger = login('parent')
    invite = client.post('/api/v1/pairing/invitations', headers=parent).json()
    assert client.post('/api/v1/pairing/redeem', headers=child, json={'token':invite['token']}).status_code == 200
    assert client.post(f"/api/v1/pairing/{invite['invitation_id']}/approve", headers=parent).status_code == 200
    rel = client.get('/api/v1/family/children', headers=parent).json()[0]['relationship_id']
    device = client.post('/api/v1/devices/register', headers=child, json={'relationship_id':rel}).json()
    headers = {'Authorization':'Bearer ' + device['credential'], 'X-Cloud-Authorization':child['Authorization']}
    batch = {'batch_id':'synthetic-batch-1', 'day':'2020-01-01', 'minutes':42}
    assert client.put('/api/v1/monitoring/preferences', headers=child, json={'device_id':device['device_id'], 'daily_usage':True}).status_code == 200
    assert client.post('/api/v1/usage/batches', headers=headers, json=batch).status_code == 200
    assert client.request('DELETE', '/api/v1/auth/account', headers=child, json={'password':'incorrect-password'}).status_code == 401
    assert len(client.get('/api/v1/family/usage', headers=parent).json()) == 1
    assert client.request('DELETE', '/api/v1/auth/account', headers=child, json={'password':child_data['password']}).status_code == 200
    assert client.get('/api/v1/auth/me', headers=child).status_code == 401
    assert client.post('/api/v1/auth/refresh', json={'refresh_token':child_tokens['refresh_token']}).status_code == 401
    assert client.post('/api/v1/usage/batches', headers=headers, json=batch).status_code in (401, 403)
    assert client.get('/api/v1/family/children', headers=parent).json() == []
    assert client.get('/api/v1/family/usage', headers=parent).json() == []
    assert client.get('/api/v1/auth/me', headers=stranger).status_code == 200


def test_parent_deletion_does_not_delete_the_child_account(monkeypatch):
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    def login(role):
        suffix = uuid.uuid4().hex
        data = {'email':f'{role}-{suffix}@example.com', 'password':f'test-{suffix}', 'role':role}
        assert client.post('/api/v1/auth/register', json=data).status_code == 201
        return data, {'Authorization':'Bearer ' + client.post('/api/v1/auth/login', json=data).json()['access_token']}
    parent_data, parent = login('parent')
    _, child = login('child')
    invite = client.post('/api/v1/pairing/invitations', headers=parent).json()
    assert client.post('/api/v1/pairing/redeem', headers=child, json={'token':invite['token']}).status_code == 200
    assert client.post(f"/api/v1/pairing/{invite['invitation_id']}/approve", headers=parent).status_code == 200
    assert client.request('DELETE', '/api/v1/auth/account', headers=parent, json={'password':parent_data['password']}).status_code == 200
    assert client.get('/api/v1/auth/me', headers=parent).status_code == 401
    assert client.get('/api/v1/auth/me', headers=child).status_code == 200
    assert client.get('/api/v1/family/relationships', headers=child).json() == []
