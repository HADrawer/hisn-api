import os
import tempfile
os.environ['SECRET_KEY'] = 'test-only-secret-not-for-production'
os.environ['DATABASE_URL'] = 'sqlite:///' + tempfile.mktemp(suffix='.db').replace('\\','/')
from fastapi.testclient import TestClient
from main import app, Base, engine
Base.metadata.create_all(engine)
from analysis import analyze_daily

client = TestClient(app)
def account(email):
    credentials={'email':email,'password':'long-password-123'}
    assert client.post('/auth/register',json=credentials).status_code == 201
    token=client.post('/auth/login',json=credentials).json()['access_token']
    return {'Authorization':'Bearer '+token}

def test_ownership_and_consent():
    first=account('first@example.com'); second=account('second@example.com')
    child=client.post('/children',headers=first,json={'name':'Test','age':12}).json()
    cid=child['id']
    assert not any(child['preferences'].values())
    assert client.get(f'/children/{cid}/activities',headers=second).status_code == 404
    activity={'category':'screen_time','minutes':60,'occurred_at':'2026-01-01T12:00:00Z','source':'demo'}
    assert client.post(f'/children/{cid}/activities',headers=first,json=activity).status_code == 403
    assert client.patch(f'/children/{cid}/preferences',headers=first,json={'screen_time':True}).status_code == 200
    assert client.post(f'/children/{cid}/activities',headers=first,json=activity).status_code == 201
    assert client.get(f'/children/{cid}/activities',headers=first).json()[0]['source'] == 'demo'
    assert client.delete(f'/children/{cid}',headers=first).status_code == 204
    assert client.get(f'/children/{cid}/activities',headers=first).status_code == 404

def test_analysis_requires_history():
    assert analyze_daily([30]*14)['status'] == 'insufficient_data'
    result=analyze_daily([50,55,60,65,70,55,65,60,50,70,55,60,65,70,300])
    assert result['status'] == 'ready'
    assert result['observed_minutes'] == 300


def test_short_token_lifetime_is_preview_only(monkeypatch):
    from main import synthetic_access_ttl
    monkeypatch.setenv('HISN_SYNTHETIC_ACCESS_TTL_SECONDS', '20')
    monkeypatch.setenv('HISN_SYNTHETIC_PREVIEW', '1')
    monkeypatch.setenv('VERCEL_ENV', 'production')
    assert synthetic_access_ttl() == 900
    monkeypatch.setenv('VERCEL_ENV', 'preview')
    assert synthetic_access_ttl() == 20
    monkeypatch.setenv('HISN_SYNTHETIC_ACCESS_TTL_SECONDS', '1')
    assert synthetic_access_ttl() == 900
    monkeypatch.setenv('HISN_SYNTHETIC_PREVIEW', '0')
    assert synthetic_access_ttl() == 900


def test_legacy_device_upload_is_not_authorized_by_preferences_alone():
    parent = account('legacy-device@example.com')
    child = client.post('/children', headers=parent, json={'name':'Test','age':12}).json()
    cid = child['id']
    assert client.patch(f'/children/{cid}/preferences', headers=parent, json={'screen_time':True}).status_code == 200
    data = {'category':'screen_time','minutes':5,'occurred_at':'2026-01-01T12:00:00Z','source':'device'}
    assert client.post(f'/children/{cid}/activities', headers=parent, json=data).status_code == 403


def test_synthetic_cloud_sessions_rotate_and_revoke(monkeypatch):
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    credentials = {'email':'cloud-parent@example.com', 'password':'long-password-123', 'role':'parent'}
    assert client.post('/api/v1/auth/register', json=credentials).status_code == 201
    result = client.post('/api/v1/auth/login', json=credentials)
    assert result.status_code == 200
    first = result.json()
    headers = {'Authorization':'Bearer ' + first['access_token']}
    assert client.get('/api/v1/auth/me', headers=headers).json()['role'] == 'parent'
    rotated = client.post('/api/v1/auth/refresh', json={'refresh_token':first['refresh_token']})
    assert rotated.status_code == 200
    assert client.post('/api/v1/auth/refresh', json={'refresh_token':first['refresh_token']}).status_code == 401
    new = rotated.json()
    new_headers = {'Authorization':'Bearer ' + new['access_token']}
    assert client.post('/api/v1/auth/logout', headers=new_headers).status_code == 200
    assert client.get('/api/v1/auth/me', headers=new_headers).status_code == 401
    assert client.post('/api/v1/auth/refresh', json={'refresh_token':new['refresh_token']}).status_code == 401
    monkeypatch.delenv('FIRASAH_CLOUD_MODE')
    assert client.post('/api/v1/auth/login', json=credentials).status_code == 503
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    monkeypatch.setenv('FIRASAH_ENV', 'production')
    assert client.post('/api/v1/auth/login', json=credentials).status_code == 503


def test_production_refuses_sqlite_configuration(monkeypatch):
    from main import validate_runtime_configuration
    import pytest
    monkeypatch.setenv('FIRASAH_ENV', 'production')
    with pytest.raises(RuntimeError, match='PostgreSQL'):
        validate_runtime_configuration()


def test_refresh_token_is_single_use_under_concurrent_requests(monkeypatch):
    """A stolen refresh token must not yield two successor sessions."""
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    credentials = {'email':'refresh-race@example.com', 'password':'long-password-123', 'role':'child'}
    assert client.post('/api/v1/auth/register', json=credentials).status_code == 201
    token = client.post('/api/v1/auth/login', json=credentials).json()['refresh_token']
    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(lambda _: client.post('/api/v1/auth/refresh', json={'refresh_token':token}), range(2)))
    assert sorted(response.status_code for response in responses) == [200, 401]
    successful = next(response.json() for response in responses if response.status_code == 200)
    assert client.get('/api/v1/auth/me', headers={'Authorization':'Bearer ' + successful['access_token']}).status_code == 200


def test_synthetic_pairing_requires_roles_and_parent_approval(monkeypatch):
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    def login(email, role):
        data = {'email':email, 'password':'long-password-123', 'role':role}
        assert client.post('/api/v1/auth/register', json=data).status_code == 201
        return {'Authorization':'Bearer ' + client.post('/api/v1/auth/login', json=data).json()['access_token']}
    parent = login('pair-parent@example.com', 'parent')
    child = login('pair-child@example.com', 'child')
    stranger = login('pair-stranger@example.com', 'parent')
    assert client.post('/api/v1/pairing/invitations', headers=child).status_code == 403
    expired = client.post('/api/v1/pairing/invitations', headers=parent).json()
    from sqlalchemy.orm import Session
    from main import SyntheticInvitation
    with Session(engine) as session:
        invitation_record = session.get(SyntheticInvitation, expired['invitation_id'])
        invitation_record.expires_at = 1
        session.commit()
    assert client.post('/api/v1/pairing/redeem', headers=child, json={'token':expired['token']}).status_code == 409
    invitation = client.post('/api/v1/pairing/invitations', headers=parent).json()
    preview = client.post('/api/v1/pairing/preview', headers=child, json={'token':invitation['token']})
    assert preview.status_code == 200 and preview.json()['parent_email'] == 'pair-parent@example.com'
    assert client.post('/api/v1/pairing/redeem', headers=stranger, json={'token':invitation['token']}).status_code == 403
    redeemed = client.post('/api/v1/pairing/redeem', headers=child, json={'token':invitation['token']})
    assert redeemed.status_code == 200
    assert client.post('/api/v1/pairing/redeem', headers=child, json={'token':invitation['token']}).status_code == 409
    ident = redeemed.json()['invitation_id']
    assert client.get(f'/api/v1/pairing/invitations/{ident}', headers=stranger).status_code == 404
    assert client.get(f'/api/v1/pairing/invitations/{ident}', headers=parent).json()['status'] == 'pending'
    assert client.post(f'/api/v1/pairing/{ident}/approve', headers=stranger).status_code == 404
    assert client.get('/api/v1/family/children', headers=parent).json() == []
    assert client.post(f'/api/v1/pairing/{ident}/approve', headers=parent).status_code == 200
    relationships = client.get('/api/v1/family/children', headers=parent).json()
    assert len(relationships) == 1
    relationship = relationships[0]['relationship_id']
    assert client.get('/api/v1/family/relationships', headers=child).json()[0]['relationship_id'] == relationship
    assert client.get('/api/v1/family/children', headers=stranger).json() == []
    device_response = client.post('/api/v1/devices/register', headers=child, json={'relationship_id':relationship})
    assert device_response.status_code == 201
    device = device_response.json()
    device_headers = {'Authorization':'Bearer ' + device['credential'], 'X-Cloud-Authorization':child['Authorization']}
    batch = {'batch_id':'synthetic-batch-1', 'day':'2020-01-01', 'minutes':42}
    assert client.post('/api/v1/usage/batches', headers={'Authorization':device_headers['Authorization']}, json=batch).status_code == 401
    assert client.post('/api/v1/usage/batches', headers={**device_headers, 'X-Cloud-Authorization':stranger['Authorization']}, json=batch).status_code == 403
    assert client.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 403
    assert client.put('/api/v1/monitoring/preferences', headers=child, json={'device_id':device['device_id'], 'daily_usage':True}).status_code == 200
    import time
    from main import cloud_current, CloudSession
    with Session(engine) as session:
        _, active_session = cloud_current(authorization=child['Authorization'], s=session)
        child_session_id = active_session.id
        active_session.expires_at = 1
        session.commit()
    assert client.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 401
    with Session(engine) as session:
        session.get(CloudSession, child_session_id).expires_at = int(time.time()) + 3600
        session.commit()
    from main import SyntheticDevice
    with Session(engine) as session:
        session.get(SyntheticDevice, device['device_id']).expires_at = 1
        session.commit()
    # A request authenticated before credential rotation must not write after
    # the replacement credential has committed.
    from main import SyntheticRelationship, SyntheticUsage, synthetic_ingest
    from fastapi import HTTPException
    import pytest
    with Session(engine) as snapshot:
        stale_device = snapshot.get(SyntheticDevice, device['device_id'])
        stale_relation = snapshot.get(SyntheticRelationship, relationship)
        _, stale_session = cloud_current(authorization=child['Authorization'], s=snapshot)
        snapshot.expunge_all()
    assert client.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 401
    assert client.post(f"/api/v1/devices/{device['device_id']}/renew", headers=stranger).status_code == 403
    renewal = client.post(f"/api/v1/devices/{device['device_id']}/renew", headers=child)
    assert renewal.status_code == 200
    with Session(engine) as write_session:
        with pytest.raises(HTTPException) as rotated:
            synthetic_ingest(SyntheticUsage(**batch), (stale_device, stale_relation, stale_session), write_session)
        assert rotated.value.status_code == 401
    assert client.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 401
    device_headers = {'Authorization':'Bearer ' + renewal.json()['credential'], 'X-Cloud-Authorization':child['Authorization']}
    assert client.post('/api/v1/usage/batches', headers=device_headers, json={**batch, 'minutes':43}).status_code == 422
    assert client.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 200
    assert client.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 200
    from concurrent.futures import ThreadPoolExecutor
    second = {'batch_id':'synthetic-batch-2', 'day':'2020-01-02', 'minutes':84}
    with ThreadPoolExecutor(max_workers=2) as executor:
        attempts = list(executor.map(lambda _: client.post('/api/v1/usage/batches', headers=device_headers, json=second).status_code, range(2)))
    assert attempts == [200, 200]
    linked = client.get('/api/v1/family/children', headers=parent).json()
    assert linked[0]['last_sync'] is not None
    records = client.get('/api/v1/family/usage', headers=parent).json()
    assert sorted(r['minutes'] for r in records) == [42, 84]
    assert all(r['relationship_id'] == relationship for r in records)
    assert client.get('/api/v1/family/usage', headers=stranger).json() == []
    # Withdrawal immediately blocks even previously acknowledged fixture
    # uploads, and only the owning child can change the setting.
    assert client.put('/api/v1/monitoring/preferences', headers=stranger, json={'device_id':device['device_id'], 'daily_usage':False}).status_code == 403
    assert client.put('/api/v1/monitoring/preferences', headers=child, json={'device_id':device['device_id'], 'daily_usage':False}).status_code == 200
    assert client.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 403
    assert client.put('/api/v1/monitoring/preferences', headers=child, json={'device_id':device['device_id'], 'daily_usage':True}).status_code == 200
    # Simulate a request whose credential was checked just before revocation.
    # The ingest operation must re-check authorization at the write boundary.
    from main import SyntheticDevice, SyntheticRelationship, SyntheticUsage, synthetic_ingest, cloud_current
    from fastapi import HTTPException
    import pytest
    with Session(engine) as stale_session:
        stale_device = stale_session.get(SyntheticDevice, device['device_id'])
        stale_relationship = stale_session.get(SyntheticRelationship, relationship)
        _, stale_cloud_session = cloud_current(authorization=child['Authorization'], s=stale_session)
        stale_session.expunge_all()
    assert client.delete(f'/api/v1/family/relationships/{relationship}', headers=parent).status_code == 200
    assert client.post(f"/api/v1/devices/{device['device_id']}/renew", headers=child).status_code == 404
    assert client.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 403
    with Session(engine) as write_session:
        with pytest.raises(HTTPException) as revoked:
            synthetic_ingest(SyntheticUsage(**batch), (stale_device, stale_relationship, stale_cloud_session), write_session)
        assert revoked.value.status_code == 403
    assert client.post('/api/v1/auth/logout', headers=child).status_code == 200
    assert client.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 401
