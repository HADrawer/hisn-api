"""Run from an independently authorized scheduler against protected Preview only."""
import os
import time
from urllib.parse import urlsplit
import httpx


def validate_url(base):
    url = urlsplit(base)
    if (url.scheme != 'https' or not (url.hostname or '').endswith('.vercel.app')
            or url.username or url.password or url.port or url.path not in ('', '/')
            or url.query or url.fragment):
        raise ValueError('An HTTPS Vercel Preview deployment URL is required')
    return base.rstrip('/') + '/api/v1/internal/retention'


def run_cleanup(client, base, token, *, bypass=None, sleep=time.sleep):
    url = validate_url(base)
    if len(token) < 32:
        raise ValueError('Cleanup authorization is not configured')
    headers = {'Authorization':'Bearer ' + token}
    if bypass: headers['x-vercel-protection-bypass'] = bypass
    for attempt in range(3):
        try:
            response = client.post(url, headers=headers, timeout=15)
            if response.status_code == 200:
                value = response.json().get('deleted')
                if not isinstance(value, int) or value < 0: raise ValueError('Invalid cleanup response')
                return value
            if response.status_code < 500: raise RuntimeError('Cleanup was not authorized')
        except httpx.TransportError:
            pass
        if attempt < 2: sleep(2 ** attempt)
    raise RuntimeError('Cleanup service unavailable')


if __name__ == '__main__':
    try:
        with httpx.Client(follow_redirects=False) as client:
            count = run_cleanup(client, os.getenv('HISN_PREVIEW_RETENTION_URL', ''),
                                os.getenv('HISN_PREVIEW_CLEANUP_TOKEN', ''),
                                bypass=os.getenv('HISN_PREVIEW_PROTECTION_BYPASS'))
        print(f'Synthetic retention cleanup completed; deleted={count}')
    except Exception:
        raise SystemExit('Synthetic retention cleanup failed; check Preview configuration.') from None
