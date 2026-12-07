import uuid


def test_parent_setup_issues_one_restricted_revocable_fictional_device_session(monkeypatch):
    from test_app import client
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    def login(role):
        data = {'email':f'{uuid.uuid4().hex}@example.com', 'password':'fictional-password-123', 'role':role}
        assert client.post('/api/v1/auth/register', json=data).status_code == 201
        token = client.post('/api/v1/auth/login', json=data).json()['access_token']
        return data, {'Authorization':'Bearer ' + token}
    parent_creds, parent = login('parent')
    _, stranger = login('parent')
    _, child = login('child')
    profile = client.post('/api/v1/family/profiles', headers=parent, json={'name':'Fictional','age':10}).json()
    assert client.post('/api/v1/family/device-setup', json={'email':parent_creds['email'],'password':'incorrect-password'}).status_code == 401
    setup = client.post('/api/v1/family/device-setup', json={'email':parent_creds['email'],'password':parent_creds['password']}).json()
    setup_header = {'Authorization':'Bearer ' + setup['setup_token']}
    assert client.get('/api/v1/family/device-setup/profiles', headers=setup_header).json()[0]['id'] == profile['id']
    assert client.post('/api/v1/family/device-setup/complete', headers=setup_header, json={'profile_id':profile['id'], 'device_name':'Test phone', 'confirmed':False}).status_code == 422
    assert client.post('/api/v1/family/device-setup/complete', headers=setup_header, json={'profile_id':profile['id'], 'device_name':'Test phone', 'confirmed':1}).status_code == 422
    assert client.post('/api/v1/family/device-setup/complete', headers=setup_header, json={'profile_id':profile['id'], 'device_name':'   ', 'confirmed':True}).status_code == 422
    selected = client.post('/api/v1/family/device-setup/complete', headers=setup_header, json={'profile_id':profile['id'], 'device_name':'Test phone', 'confirmed':True})
    assert selected.status_code == 201
    assert client.post('/api/v1/family/device-setup/complete', headers=setup_header, json={'profile_id':profile['id'], 'device_name':'Test phone', 'confirmed':True}).status_code == 401
    device = {'Authorization':'Bearer ' + selected.json()['device_token']}
    assert client.get('/api/v1/family/device/me', headers=device).json()['profile_id'] == profile['id']
    renewed = client.post('/api/v1/family/device/renew', headers=device)
    assert renewed.status_code == 200
    assert renewed.json()['synthetic'] is True
    assert client.post('/api/v1/family/device/renew', headers=device).status_code == 401
    device = {'Authorization':'Bearer ' + renewed.json()['device_token']}
    assert client.get('/api/v1/family/device/me', headers=device).json()['profile_id'] == profile['id']
    assert client.get('/api/v1/family/profiles', headers=device).status_code == 401
    assert client.get('/api/v1/family/device/me', headers=child).status_code == 401
    device_id = selected.json()['device_id']
    assert client.delete(f'/api/v1/family/devices/{device_id}', headers=stranger).status_code == 404
    assert client.delete(f'/api/v1/family/devices/{device_id}', headers=parent).status_code == 204
    assert client.get('/api/v1/family/device/me', headers=device).status_code == 401
