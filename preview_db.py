"""Read-only inspection of an explicitly identified Neon Preview database.

This utility does not run migrations, create tables, or inspect row contents.
It never uses DATABASE_URL, which may point at Production.
"""
import json
import os

import certifi
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url


def _endpoint(value):
    return value.strip().lower().split('.')[0].removesuffix('-pooler')


def validate_preview_url(raw_url, preview_endpoint, production_endpoint):
    preview, production = _endpoint(preview_endpoint), _endpoint(production_endpoint)
    if not preview or not production or preview == production:
        raise ValueError('Distinct preview and production endpoint identifiers are required')
    try:
        url = make_url(raw_url)
        hostname = (url.host or '').lower()
        if (url.get_backend_name() != 'postgresql' or not hostname.endswith('.neon.tech')
                or _endpoint(hostname) != preview
                or url.query.get('sslmode') not in ('require', 'verify-ca', 'verify-full')):
            raise ValueError('Invalid isolated Preview connection')
        # The standard Neon URI may request encryption without authenticating
        # the server. Require hostname and CA verification for this tool.
        return url.set(drivername='postgresql+psycopg').update_query_dict(
            {'sslmode':'verify-full', 'sslrootcert':certifi.where()})
    except Exception:
        raise ValueError('Invalid isolated Preview connection') from None


def inspect_preview():
    url = validate_preview_url(os.getenv('HISN_PREVIEW_DATABASE_URL', ''),
                               os.getenv('HISN_PREVIEW_NEON_ENDPOINT', ''),
                               os.getenv('HISN_PRODUCTION_NEON_ENDPOINT', ''))
    engine = create_engine(url, connect_args={'connect_timeout': 10})
    try:
        with engine.connect() as connection:
            connection.execute(text('SET TRANSACTION READ ONLY'))
            tables = inspect(connection).get_table_names(schema='public')
            quote = connection.dialect.identifier_preparer.quote
            nonempty = 0
            for name in tables:
                query = text(f'SELECT EXISTS (SELECT 1 FROM {quote("public")}.{quote(name)} LIMIT 1)')
                nonempty += bool(connection.execute(query).scalar_one())
            return {'connected': True, 'public_tables': len(tables), 'nonempty_tables': nonempty}
    finally:
        engine.dispose()


if __name__ == '__main__':
    try:
        print(json.dumps(inspect_preview()))
    except Exception:
        raise SystemExit('Preview inspection failed; check the isolated connection and endpoint identifiers.') from None
