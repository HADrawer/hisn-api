import uuid


def test_notification_preferences_are_parent_scoped_and_firebase_registration_is_removed(monkeypatch):
    from test_app import client
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    def login(role):
        creds = {'email':f'{uuid.uuid4().hex}@example.com', 'password':'fictional-password-123', 'role':role}
        assert client.post('/api/v1/auth/register', json=creds).status_code == 201
        return {'Authorization':'Bearer ' + client.post('/api/v1/auth/login', json=creds).json()['access_token']}
    parent, other, child = login('parent'), login('parent'), login('child')
    assert client.put('/api/v1/notifications/device', headers=parent, json={'token':'fictional'}).status_code in (404, 405)
    assert client.put('/api/v1/notifications/preferences', headers=child, json={'enabled':True}).status_code == 403
    assert client.put('/api/v1/notifications/preferences', headers=parent, json={'enabled':True}).status_code == 200
    assert client.get('/api/v1/notifications/preferences', headers=other).json()['enabled'] is False
    assert client.get('/api/v1/notifications', headers=other).json() == []
