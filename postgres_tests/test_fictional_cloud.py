"""Opt-in synthetic integration against an already migrated Preview database.

Run this file in a separate pytest process. It intentionally never creates,
alters, truncates or drops schema objects and never falls back to DATABASE_URL.
"""
import os
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import certifi
from sqlalchemy.engine import make_url


@pytest.fixture(scope='module')
def api():
    if os.getenv('HISN_RUN_PREVIEW_POSTGRES_TESTS') != '1':
        pytest.skip('Dedicated Preview PostgreSQL tests were not explicitly enabled')
    raw_url = os.getenv('HISN_PREVIEW_DATABASE_URL', '')
    expected_branch = os.getenv('HISN_EXPECTED_PREVIEW_BRANCH_ID', '')
    if not expected_branch.startswith('br-') or os.getenv('HISN_CONFIRMED_MAIN_BRANCH_DIFFERENT') != '1':
        pytest.fail('Verified Preview branch and separate main branch confirmation required')
    try:
        url = make_url(raw_url)
        if url.get_backend_name() != 'postgresql' or not (url.host or '').endswith('.neon.tech'):
            raise ValueError()
        url = url.set(drivername='postgresql+psycopg').update_query_dict(
            {'sslmode':'verify-full', 'sslrootcert':certifi.where()})
    except Exception:
        pytest.fail('A valid TLS-enabled Neon URL is required', pytrace=False)
    if 'main' in sys.modules:
        pytest.fail('Run PostgreSQL tests separately to avoid importing the SQLite test backend')
    os.environ['DATABASE_URL'] = url.render_as_string(hide_password=False)
    os.environ['FIRASAH_ENV'] = 'development'
    os.environ['FIRASAH_CLOUD_MODE'] = 'synthetic'
    os.environ['SECRET_KEY'] = uuid.uuid4().hex + uuid.uuid4().hex
    from fastapi.testclient import TestClient
    from sqlalchemy import text
    from main import app, engine
    try:
        with engine.connect() as connection:
            branch = connection.execute(text("SELECT current_setting('neon.branch_id', true)")).scalar_one()
            if branch != expected_branch:
                pytest.fail('Neon branch ID does not match the verified Preview branch', pytrace=False)
            revision = connection.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
    except Exception:
        pytest.fail('Could not verify the migrated Preview schema', pytrace=False)
    if revision != '0009':
        pytest.fail('Unexpected migration revision; do not run synthetic integration tests')
    with TestClient(app) as client:
        yield client
    engine.dispose()


def test_synthetic_pairing_sync_isolation_and_revocation(api):
    suffix = uuid.uuid4().hex
    def login(role):
        data = {'email':f'{role}-{uuid.uuid4().hex}@example.com',
                'password':f'test-{suffix}', 'role':role}
        assert api.post('/api/v1/auth/register', json=data).status_code == 201
        response = api.post('/api/v1/auth/login', json=data)
        assert response.status_code == 200
        return {'Authorization':'Bearer ' + response.json()['access_token']}, response.json()

    (parent, parent_tokens), (child, _), (stranger, _) = login('parent'), login('child'), login('parent')
    assert api.get('/api/v1/family/usage').status_code == 401
    rotated = api.post('/api/v1/auth/refresh', json={'refresh_token':parent_tokens['refresh_token']})
    assert rotated.status_code == 200
    assert api.post('/api/v1/auth/refresh', json={'refresh_token':parent_tokens['refresh_token']}).status_code == 401
    parent = {'Authorization':'Bearer ' + rotated.json()['access_token']}
    assert api.post('/api/v1/pairing/invitations', headers=child).status_code == 403
    expired = api.post('/api/v1/pairing/invitations', headers=parent).json()
    from sqlalchemy.orm import Session
    from main import engine, SyntheticInvitation
    with Session(engine) as session:
        session.get(SyntheticInvitation, expired['invitation_id']).expires_at = 1
        session.commit()
    assert api.post('/api/v1/pairing/redeem', headers=child, json={'token':expired['token']}).status_code == 409
    invite = api.post('/api/v1/pairing/invitations', headers=parent).json()
    assert api.post('/api/v1/pairing/redeem', headers=child, json={'token':invite['token']}).status_code == 200
    assert api.post('/api/v1/pairing/redeem', headers=child, json={'token':invite['token']}).status_code == 409
    assert api.post(f"/api/v1/pairing/{invite['invitation_id']}/approve", headers=stranger).status_code == 404
    assert api.post(f"/api/v1/pairing/{invite['invitation_id']}/approve", headers=parent).status_code == 200
    relationship = api.get('/api/v1/family/children', headers=parent).json()[0]['relationship_id']
    device = api.post('/api/v1/devices/register', headers=child, json={'relationship_id':relationship}).json()
    device_headers = {'Authorization':'Bearer ' + device['credential'], 'X-Cloud-Authorization':child['Authorization']}
    batch = {'batch_id':'synthetic-batch-1', 'day':'2020-01-01', 'minutes':42}
    assert api.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 403
    assert api.put('/api/v1/monitoring/preferences', headers=child, json={'device_id':device['device_id'], 'daily_usage':True}).status_code == 200
    import time
    from main import cloud_current, CloudSession
    with Session(engine) as session:
        _, active_session = cloud_current(authorization=child['Authorization'], s=session)
        child_session_id = active_session.id
        active_session.expires_at = 1
        session.commit()
    assert api.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 401
    with Session(engine) as session:
        session.get(CloudSession, child_session_id).expires_at = int(time.time()) + 3600
        session.commit()
    from main import SyntheticDevice
    with Session(engine) as session:
        session.get(SyntheticDevice, device['device_id']).expires_at = 1
        session.commit()
    assert api.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 401
    assert api.post(f"/api/v1/devices/{device['device_id']}/renew", headers=stranger).status_code == 403
    # Preserve the identity checked before rotation to exercise the actual
    # PostgreSQL write-time check after the new credential commits.
    from main import SyntheticRelationship, SyntheticUsage, synthetic_ingest
    from fastapi import HTTPException
    with Session(engine) as session:
        stale_device = session.get(SyntheticDevice, device['device_id'])
        stale_relationship = session.get(SyntheticRelationship, relationship)
        _, stale_session = cloud_current(authorization=child['Authorization'], s=session)
        session.expunge_all()
    renewed = api.post(f"/api/v1/devices/{device['device_id']}/renew", headers=child)
    assert renewed.status_code == 200
    with Session(engine) as session:
        with pytest.raises(HTTPException) as rejected:
            synthetic_ingest(SyntheticUsage(**batch), (stale_device, stale_relationship, stale_session), session)
        assert rejected.value.status_code == 401
    assert api.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 401
    device_headers = {'Authorization':'Bearer ' + renewed.json()['credential'], 'X-Cloud-Authorization':child['Authorization']}
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: api.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code, range(2)))
    assert results == [200, 200]
    assert [record['minutes'] for record in api.get('/api/v1/family/usage', headers=parent).json()] == [42]
    assert api.get('/api/v1/family/usage', headers=stranger).json() == []
    assert api.put('/api/v1/monitoring/preferences', headers=child, json={'device_id':device['device_id'], 'daily_usage':False}).status_code == 200
    assert api.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 403
    assert api.put('/api/v1/monitoring/preferences', headers=child, json={'device_id':device['device_id'], 'daily_usage':True}).status_code == 200
    from fastapi import HTTPException
    from main import SyntheticDevice, SyntheticRelationship, SyntheticUsage, synthetic_ingest, cloud_current
    with Session(engine) as session:
        stale_device = session.get(SyntheticDevice, device['device_id'])
        stale_relationship = session.get(SyntheticRelationship, relationship)
        _, stale_cloud_session = cloud_current(authorization=child['Authorization'], s=session)
        session.expunge_all()
    assert api.delete(f'/api/v1/family/relationships/{relationship}', headers=parent).status_code == 200
    assert api.post(f"/api/v1/devices/{device['device_id']}/renew", headers=child).status_code == 404
    assert api.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 403
    with Session(engine) as session:
        with pytest.raises(HTTPException) as revoked:
            synthetic_ingest(SyntheticUsage(**batch), (stale_device, stale_relationship, stale_cloud_session), session)
        assert revoked.value.status_code == 403
    assert api.post('/api/v1/auth/logout', headers=child).status_code == 200
    assert api.post('/api/v1/usage/batches', headers=device_headers, json=batch).status_code == 401


def test_sixty_day_synthetic_history_on_postgres(api):
    from synthetic_fixtures import history_fixture
    def login(role):
        suffix = uuid.uuid4().hex
        data = {'email':f'{role}-{suffix}@example.com', 'password':f'test-{suffix}', 'role':role}
        assert api.post('/api/v1/auth/register', json=data).status_code == 201
        return {'Authorization':'Bearer ' + api.post('/api/v1/auth/login', json=data).json()['access_token']}
    parent, child, stranger = login('parent'), login('child'), login('parent')
    invitation = api.post('/api/v1/pairing/invitations', headers=parent).json()
    assert api.post('/api/v1/pairing/redeem', headers=child, json={'token':invitation['token']}).status_code == 200
    assert api.post(f"/api/v1/pairing/{invitation['invitation_id']}/approve", headers=parent).status_code == 200
    rel = api.get('/api/v1/family/children', headers=parent).json()[0]['relationship_id']
    device = api.post('/api/v1/devices/register', headers=child, json={'relationship_id':rel}).json()
    assert api.put('/api/v1/monitoring/preferences', headers=child, json={'device_id':device['device_id'], 'daily_usage':True}).status_code == 200
    headers = {'Authorization':'Bearer ' + device['credential'], 'X-Cloud-Authorization':child['Authorization']}
    for index in range(60):
        row = history_fixture(index)
        batch = {'batch_id':row['batch_id'], 'day':row['day'].isoformat(), 'minutes':row['minutes']}
        assert api.post('/api/v1/usage/batches', headers=headers, json=batch).status_code == 200
    assert api.post('/api/v1/usage/batches', headers=headers, json=batch).status_code == 200
    result = api.get(f'/api/v1/family/children/{rel}/analysis', headers=parent)
    assert result.status_code == 200 and result.json()['model']['observed_minutes'] == 360
    assert api.get(f'/api/v1/family/children/{rel}/analysis', headers=stranger).status_code == 404
