"""Development endpoints must never turn pairing into verified guardianship."""
import uuid

from test_app import client


def test_guardian_verification_requires_independent_provider(monkeypatch):
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    suffix = uuid.uuid4().hex

    def login(role):
        data = {'email': f'{role}-{uuid.uuid4().hex}@example.com',
                'password': f'test-{suffix}', 'role': role}
        assert client.post('/api/v1/auth/register', json=data).status_code == 201
        response = client.post('/api/v1/auth/login', json=data)
        return {'Authorization': 'Bearer ' + response.json()['access_token']}

    parent, child, stranger = login('parent'), login('child'), login('parent')
    invite = client.post('/api/v1/pairing/invitations', headers=parent).json()
    client.post('/api/v1/pairing/redeem', headers=child, json={'token': invite['token']})
    client.post(f"/api/v1/pairing/{invite['invitation_id']}/approve", headers=parent)
    rel = client.get('/api/v1/family/children', headers=parent).json()[0]['relationship_id']

    path = f'/api/v1/guardian/{rel}'
    assert client.post(path + '/requests', headers=child).status_code == 403
    assert client.post(path + '/requests', headers=stranger).status_code == 404
    requested = client.post(path + '/requests', headers=parent)
    assert requested.status_code == 201
    assert requested.json()['status'] == 'pending'
    assert requested.json()['verification_available'] is False
    assert client.get(path, headers=child).json()['status'] == 'pending'
    assert client.get(path, headers=stranger).status_code == 404
    assert client.post(path + '/verify', headers=parent).status_code == 404
    consent = {'policy_version': '1', 'daily_usage': True}
    assert client.post(f'/api/v1/real-monitoring/{rel}/consent', headers=parent, json=consent).status_code == 403
    # Simulate a trusted provider result directly in the test database. No
    # client-facing route can set this status, and no real uploads exist.
    from sqlalchemy.orm import Session
    from sqlalchemy import select
    from main import engine, GuardianAuthorization
    with Session(engine) as session:
        guardian = session.scalar(select(GuardianAuthorization).where(GuardianAuthorization.relationship_id == rel))
        guardian.status = 'verified'
        session.commit()
    assert client.post(f'/api/v1/real-monitoring/{rel}/consent', headers=child, json=consent).status_code == 403
    approved = client.post(f'/api/v1/real-monitoring/{rel}/consent', headers=parent, json=consent)
    assert approved.status_code == 201
    assert approved.json()['status'] == 'active'
    assert client.get(f'/api/v1/real-monitoring/{rel}/consent', headers=child).json()['status'] == 'active'
    monkeypatch.setenv('HISN_MONITORING_POLICY_VERSION', '2')
    assert client.get(f'/api/v1/real-monitoring/{rel}/consent', headers=child).json()['status'] == 'reconsent_required'
    assert client.post(f'/api/v1/real-monitoring/{rel}/consent', headers=parent, json=consent).status_code == 409
    consent['policy_version'] = '2'
    assert client.post(f'/api/v1/real-monitoring/{rel}/consent', headers=parent, json=consent).status_code == 201
    with Session(engine) as session:
        guardian = session.scalar(select(GuardianAuthorization).where(GuardianAuthorization.relationship_id == rel))
        guardian.expires_at = 1
        session.commit()
    assert client.get(path, headers=child).json()['status'] == 'expired'
    assert client.get(f'/api/v1/real-monitoring/{rel}/consent', headers=child).json()['status'] == 'guardian_unverified'
    assert client.delete(f'/api/v1/real-monitoring/{rel}/consent', headers=child).json()['status'] == 'withdrawn'
    assert client.get(f'/api/v1/real-monitoring/{rel}/consent', headers=stranger).status_code == 404
    assert client.delete(path, headers=child).status_code == 200
    assert client.get(path, headers=parent).json()['status'] == 'revoked'
