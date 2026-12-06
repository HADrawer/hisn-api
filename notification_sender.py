"""Privacy-preserving synthetic push; no user or child data in the payload."""
import json
import os


def send_generic_notification(token):
    if (os.getenv('VERCEL_ENV') == 'production' or os.getenv('FIRASAH_ENV') != 'development' or os.getenv('FIRASAH_CLOUD_MODE') != 'synthetic'
            or os.getenv('HISN_ENABLE_SYNTHETIC_FCM') != '1'):
        return False
    raw = os.getenv('HISN_FIREBASE_CREDENTIALS_JSON', '')
    if not raw:
        return False
    try:
        import firebase_admin
        from firebase_admin import credentials, messaging
        try:
            app = firebase_admin.get_app('hisn-synthetic')
        except ValueError:
            app = firebase_admin.initialize_app(credentials.Certificate(json.loads(raw)), name='hisn-synthetic')
        message = messaging.Message(fid=token, notification=messaging.Notification(
            title='HISN', body='A demo update is available. Open the app to view it.'),
            data={'kind':'synthetic_notification'})
        messaging.send(message, app=app)
        return True
    except Exception:
        return False
