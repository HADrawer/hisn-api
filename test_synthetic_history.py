from datetime import date, timedelta
import pytest


def test_sixty_day_history_is_fixed_and_contains_explicit_scenarios():
    from synthetic_fixtures import history_fixture, fixture_for_batch
    rows = [history_fixture(i) for i in range(60)]
    assert len(rows) == 60
    assert rows[0]['day'] == date(2020, 2, 1)
    assert rows[-1]['day'] == rows[0]['day'] + timedelta(days=59)
    assert rows[-1]['minutes'] == 360
    assert sum(row['night_minutes'] > 0 for row in rows) == 4
    assert all(fixture_for_batch(row['batch_id']) == (row['day'], row['minutes']) for row in rows)
    assert fixture_for_batch('synthetic-history-v1-60') is None
    assert fixture_for_batch('real-child-activity') is None
    with pytest.raises(ValueError): history_fixture(60)


def test_sixty_day_evaluation_is_explainable_and_deterministic():
    from synthetic_fixtures import history_fixture
    from analysis import summarize_history
    rows = [history_fixture(i) for i in range(60)]
    result = summarize_history([(row['day'], row['minutes']) for row in rows])
    assert result['status'] == 'ready'
    assert result['model']['observed_minutes'] == 360
    assert result['model']['anomaly_score'] > 0
    assert result['model']['risk'] in ('medium', 'high')
    assert 'not proof of harm' in result['limitations']


def test_rolling_evaluation_reports_separate_model_and_rule_results():
    from synthetic_fixtures import evaluate_history
    result = evaluate_history()
    assert result['synthetic'] is True
    assert result['scenarios']['spike']['days'] == 1
    assert result['scenarios']['spike']['model_flagged'] == 1
    assert result['scenarios']['gradual_increase']['days'] == 19
    assert result['scenarios']['nighttime_example']['days'] > 0
    assert 'rule_flagged' in result['scenarios']['normal']
    assert 'not evidence of harm' in result['limitations']


def test_sixty_day_fixture_sync_is_authorized_deduplicated_and_analyzed(monkeypatch):
    import uuid
    from test_app import client
    from synthetic_fixtures import history_fixture
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    def login(role):
        suffix = uuid.uuid4().hex
        data = {'email':f'{role}-{suffix}@example.com', 'password':f'test-{suffix}', 'role':role}
        assert client.post('/api/v1/auth/register', json=data).status_code == 201
        return {'Authorization':'Bearer ' + client.post('/api/v1/auth/login', json=data).json()['access_token']}
    parent, child, stranger = login('parent'), login('child'), login('parent')
    invite = client.post('/api/v1/pairing/invitations', headers=parent).json()
    assert client.post('/api/v1/pairing/redeem', headers=child, json={'token':invite['token']}).status_code == 200
    assert client.post(f"/api/v1/pairing/{invite['invitation_id']}/approve", headers=parent).status_code == 200
    relation = client.get('/api/v1/family/children', headers=parent).json()[0]['relationship_id']
    device = client.post('/api/v1/devices/register', headers=child, json={'relationship_id':relation}).json()
    headers = {'Authorization':'Bearer ' + device['credential'], 'X-Cloud-Authorization':child['Authorization']}
    first = history_fixture(0)
    payload = {'batch_id':first['batch_id'], 'day':first['day'].isoformat(), 'minutes':first['minutes']}
    assert client.post('/api/v1/usage/batches', headers=headers, json=payload).status_code == 403
    assert client.put('/api/v1/monitoring/preferences', headers=child, json={'device_id':device['device_id'], 'daily_usage':True}).status_code == 200
    for index in range(60):
        row = history_fixture(index)
        payload = {'batch_id':row['batch_id'], 'day':row['day'].isoformat(), 'minutes':row['minutes']}
        assert client.post('/api/v1/usage/batches', headers=headers, json=payload).status_code == 200
    assert client.post('/api/v1/usage/batches', headers=headers, json=payload).status_code == 200
    assert client.post('/api/v1/usage/batches', headers=headers, json={**payload, 'minutes':361}).status_code == 422
    result = client.get(f'/api/v1/family/children/{relation}/analysis', headers=parent)
    assert result.status_code == 200 and result.json()['status'] == 'ready'
    assert result.json()['model']['observed_minutes'] == 360
    assert client.get(f'/api/v1/family/children/{relation}/analysis', headers=stranger).status_code == 404
    notification = client.post(f'/api/v1/notifications/analysis/{relation}', headers=parent)
    assert notification.status_code == 200 and notification.json()['created']
    notification_id = notification.json()['id']
    assert client.get('/api/v1/notifications', headers=stranger).json() == []
    assert client.post(f'/api/v1/notifications/{notification_id}/read', headers=stranger).status_code == 404
    assert client.post(f'/api/v1/notifications/{notification_id}/read', headers=parent).status_code == 200
    assert client.get('/api/v1/notifications', headers=parent).json()[0]['read'] is True
    assert len(client.get('/api/v1/family/usage', headers=parent).json()) == 60
    assert client.delete(f'/api/v1/family/relationships/{relation}', headers=parent).status_code == 200
    assert client.get('/api/v1/notifications', headers=parent).json() == []
    assert client.post('/api/v1/usage/batches', headers=headers, json=payload).status_code == 403
