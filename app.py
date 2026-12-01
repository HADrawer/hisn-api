"""Public deployment entrypoint. Child-data APIs remain disabled by design.

The synthetic development API remains in main.py and is not mounted here.
"""
import os

from fastapi import FastAPI, HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

app = FastAPI(title='HISN API', docs_url=None, redoc_url=None, openapi_url=None)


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
