"""Public deployment entrypoint. Child-data APIs remain disabled by design.

The synthetic development API remains in main.py and is not mounted here.
"""
import os
import certifi

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

app = FastAPI(title='HISN API', docs_url=None, redoc_url=None, openapi_url=None)


def synthetic_preview_config(environment):
    """Return a verified-TLS URL only for an explicitly enabled Preview."""
    if (environment.get('VERCEL_ENV') != 'preview'
            or environment.get('HISN_SYNTHETIC_PREVIEW') != '1'
            or not environment.get('HISN_PREVIEW_BRANCH_ID', '').startswith('br-')
            or len(environment.get('SECRET_KEY', '')) < 32):
        return None
    try:
        url = make_url(environment.get('HISN_PREVIEW_DATABASE_URL', ''))
        if url.get_backend_name() != 'postgresql' or not (url.host or '').endswith('.neon.tech'):
            return None
        return url.set(drivername='postgresql+psycopg').update_query_dict(
            {'sslmode':'verify-full', 'sslrootcert':certifi.where()})
    except Exception:
        return None


_preview_url = synthetic_preview_config(os.environ)
if _preview_url is not None:
    # Only the synthetic API is mounted, and only in the gated Preview runtime.
    # It accepts example.com accounts and two fixed fictional usage fixtures.
    os.environ['DATABASE_URL'] = _preview_url.render_as_string(hide_password=False)
    os.environ['FIRASAH_ENV'] = 'development'
    os.environ['FIRASAH_CLOUD_MODE'] = 'synthetic'
    from main import app as _synthetic_app, engine as _preview_engine

    for _route in _synthetic_app.router.routes:
        if getattr(_route, 'path', '').startswith('/api/v1/'):
            app.router.routes.append(_route)

    @app.middleware('http')
    async def verify_preview_branch(request, call_next):
        if request.url.path.startswith('/api/v1/'):
            try:
                with _preview_engine.connect() as connection:
                    branch = connection.execute(text("SELECT current_setting('neon.branch_id', true)")).scalar_one()
                if branch != os.environ['HISN_PREVIEW_BRANCH_ID']:
                    raise ValueError('Preview branch mismatch')
            except Exception:
                return JSONResponse(status_code=503, content={'detail':'Preview service unavailable'})
        return await call_next(request)


@app.get('/health')
def health():
    return {'status': 'ok', 'service': 'hisn-api', 'child_data_enabled': False}


@app.get('/ready')
def ready():
    configured = os.getenv('DATABASE_URL', '')
    try:
        url = make_url(configured)
        if url.get_backend_name() != 'postgresql':
            raise ValueError('PostgreSQL required')
        url = url.set(drivername='postgresql+psycopg')
        engine = create_engine(url, pool_pre_ping=True, connect_args={'connect_timeout': 5})
        try:
            with engine.connect() as connection:
                connection.execute(text('SELECT 1'))
        finally:
            engine.dispose()
    except Exception:
        raise HTTPException(status_code=503, detail='Service is not ready') from None
    return {'status': 'ready', 'database': 'postgresql', 'child_data_enabled': False}
