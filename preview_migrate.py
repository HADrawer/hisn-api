"""Explicitly migrate only a separately verified synthetic Neon Preview branch."""
import os

from sqlalchemy import create_engine, text
from preview_db import validate_preview_url


def verify_target(actual_branch, expected_branch, revision):
    if (not expected_branch.startswith('br-') or actual_branch != expected_branch
            or revision not in ('0005', '0006', '0007', '0008', '0009', '0010', '0011', '0012')):
        raise ValueError('Preview branch or revision could not be verified')


def main():
    if os.getenv('HISN_CONFIRMED_MAIN_BRANCH_DIFFERENT') != '1':
        raise ValueError('Confirm the Preview branch differs from main')
    url = validate_preview_url(os.getenv('HISN_PREVIEW_DATABASE_URL', ''),
                               os.getenv('HISN_PREVIEW_NEON_ENDPOINT', ''),
                               os.getenv('HISN_PRODUCTION_NEON_ENDPOINT', ''))
    engine = create_engine(url, connect_args={'connect_timeout': 10})
    try:
        with engine.connect() as conn:
            branch = conn.execute(text("SELECT current_setting('neon.branch_id', true)")).scalar_one()
            revision = conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
            verify_target(branch, os.getenv('HISN_EXPECTED_PREVIEW_BRANCH_ID', ''), revision)
            # Alembic's model import reads this variable. The already verified
            # connection, not a second independently resolved URL, is used.
            os.environ['DATABASE_URL'] = url.render_as_string(hide_password=False)
            from alembic import command
            from alembic.config import Config
            config = Config('alembic.ini')
            config.attributes['connection'] = conn
            command.upgrade(config, 'head')
            conn.commit()
            print('Verified Preview migration completed.')
    finally:
        engine.dispose()


if __name__ == '__main__':
    try:
        main()
    except Exception:
        raise SystemExit('Preview migration failed; no connection details are displayed.') from None
