import uuid


def test_parent_managed_fictional_profiles_are_scoped_and_priority_is_manual(monkeypatch):
    from test_app import client
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    def login(role):
        data = {'email':f'{uuid.uuid4().hex}@example.com', 'password':'fictional-password-123', 'role':role}
        assert client.post('/api/v1/auth/register', json=data).status_code == 201
        return {'Authorization':'Bearer ' + client.post('/api/v1/auth/login', json=data).json()['access_token']}
    parent, stranger, child = login('parent'), login('parent'), login('child')
    created = []
    for name, priority in [('Ahmed',90), ('Mohammed',70), ('Maryam',50)]:
        response = client.post('/api/v1/family/profiles', headers=parent, json={'name':name, 'age':12, 'importance':priority})
        assert response.status_code == 201
        created.append(response.json())
    assert len({p['id'] for p in created}) == 3
    assert client.get('/api/v1/family/profiles', headers=stranger).json() == []
    assert client.get('/api/v1/family/profiles', headers=child).status_code == 403
    target = created[0]['id']
    assert client.patch(f'/api/v1/family/profiles/{target}', headers=stranger, json={'importance':5}).status_code == 404
    assert client.patch(f'/api/v1/family/profiles/{target}', headers=parent, json={'importance':101}).status_code == 422
    assert client.patch(f'/api/v1/family/profiles/{target}', headers=parent, json={'importance':30}).json()['importance'] == 30
    assert client.delete(f'/api/v1/family/profiles/{target}', headers=stranger).status_code == 404
    assert client.delete(f'/api/v1/family/profiles/{target}', headers=parent).status_code == 204
    assert len(client.get('/api/v1/family/profiles', headers=parent).json()) == 2
