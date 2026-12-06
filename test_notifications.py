import uuid

from cryptography.fernet import Fernet


def test_notification_registration_privacy_and_session_ownership(monkeypatch):
    from test_app import client
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    monkeypatch.setenv('HISN_NOTIFICATION_ENCRYPTION_KEY', Fernet.generate_key().decode())
    def login(role):
        creds = {'email':f'{uuid.uuid4().hex}@example.com', 'password':'test-password-long', 'role':role}
        assert client.post('/api/v1/auth/register', json=creds).status_code == 201
        return {'Authorization':'Bearer ' + client.post('/api/v1/auth/login', json=creds).json()['access_token']}
    parent, other, child = login('parent'), login('parent'), login('child')
    token = 'fictional-fcm-token-' + uuid.uuid4().hex
    assert client.put('/api/v1/notifications/device', headers=child, json={'token':token}).status_code == 403
    assert client.put('/api/v1/notifications/device', headers=parent, json={'token':token}).status_code == 200
    from main import NotificationDevice, engine
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    with Session(engine) as db:
        stored = db.scalar(select(NotificationDevice).where(NotificationDevice.token_hash.is_not(None)))
        assert token not in stored.encrypted_token
    assert client.put('/api/v1/notifications/device', headers=other, json={'token':token}).status_code == 409
    assert client.get('/api/v1/notifications', headers=other).json() == []
    assert client.put('/api/v1/notifications/preferences', headers=parent, json={'enabled':True}).status_code == 200
    assert client.get('/api/v1/notifications/preferences', headers=parent).json()['enabled'] is True
    assert client.delete('/api/v1/notifications/device', headers=other).status_code == 204
    assert client.delete('/api/v1/notifications/device', headers=parent).status_code == 204


def test_fcm_sender_fails_closed_without_credentials(monkeypatch):
    from notification_sender import send_generic_notification
    monkeypatch.delenv('HISN_ENABLE_SYNTHETIC_FCM', raising=False)
    assert send_generic_notification('fictional-token') is False


def test_fcm_payload_contains_no_child_information(monkeypatch):
    import sys
    from types import SimpleNamespace
    from notification_sender import send_generic_notification
    monkeypatch.setenv('FIRASAH_ENV', 'development')
    monkeypatch.setenv('FIRASAH_CLOUD_MODE', 'synthetic')
    monkeypatch.setenv('HISN_ENABLE_SYNTHETIC_FCM', '1')
    monkeypatch.setenv('HISN_FIREBASE_CREDENTIALS_JSON', '{}')
    sent = []
    class Message:
        def __init__(self, **kwargs): self.fields = kwargs
    messaging = SimpleNamespace(Message=Message, Notification=lambda **kwargs: kwargs,
                                send=lambda message, app: sent.append(message.fields))
    fake = SimpleNamespace(get_app=lambda _: 'fake-app', credentials=SimpleNamespace(), messaging=messaging)
    monkeypatch.setitem(sys.modules, 'firebase_admin', fake)
    assert send_generic_notification('fictional-fid') is True
    assert sent[0]['data'] == {'kind':'synthetic_notification'}
    assert sent[0]['fid'] == 'fictional-fid'
