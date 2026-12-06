import pytest


def test_synthetic_multifeature_evaluation_is_reproducible_and_disjoint():
    from multifeature_analysis import evaluate_synthetic
    first = evaluate_synthetic()
    assert first == evaluate_synthetic()
    assert first['training_days'] == 60 and first['evaluation_days'] == 40
    assert first['synthetic'] is True
    assert set(first['confusion_matrix']) == {'tp', 'fp', 'tn', 'fn'}
    assert sum(first['confusion_matrix'].values()) == 40
    for metric in ('precision', 'recall', 'f1', 'false_positive_rate'):
        assert 0 <= first[metric] <= 1
    assert 'not clinical' in first['limitations'].lower()


def test_features_reject_missing_and_impossible_nighttime_data():
    from datetime import date
    from multifeature_analysis import feature_vector
    row = {'day':date(2024, 1, 1), 'minutes':60, 'night_minutes':61,
           'sessions':2, 'app_shares':[.5, .5]}
    with pytest.raises(ValueError): feature_vector(row, 60)
    with pytest.raises(ValueError): feature_vector({**row, 'night_minutes':0, 'app_shares':[]}, 60)


def test_parent_endpoint_serializes_benchmark_and_rejects_child(monkeypatch):
    import uuid
    from test_app import client
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    def login(role):
        data = {'email':f'{uuid.uuid4().hex}@example.com', 'password':'fictional-password-123', 'role':role}
        assert client.post('/api/v1/auth/register', json=data).status_code == 201
        return {'Authorization':'Bearer ' + client.post('/api/v1/auth/login', json=data).json()['access_token']}
    parent, child = login('parent'), login('child')
    assert client.get('/api/v1/dev/synthetic-analysis-evaluation', headers=child).status_code == 403
    response = client.get('/api/v1/dev/synthetic-analysis-evaluation', headers=parent)
    assert response.status_code == 200
    assert sum(response.json()['confusion_matrix'].values()) == 40
