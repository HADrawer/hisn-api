import os
import subprocess
import sys

from sqlalchemy import create_engine, inspect, text


def test_guardian_migration_upgrades_fresh_database(tmp_path):
    url = 'sqlite:///' + (tmp_path / 'migration.db').as_posix()
    env = {**os.environ, 'DATABASE_URL': url}
    result = subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    engine = create_engine(url)
    try:
        tables = inspect(engine).get_table_names()
        assert 'guardian_authorizations' in tables
        assert 'monitoring_consents' in tables
        assert 'privacy_audit_events' in tables
        assert 'api_rate_limits' in tables
        assert 'synthetic_deleted_batches' in tables
        assert 'notification_devices' in tables
        assert 'notification_preferences' in tables
        assert 'synthetic_notifications' in tables
        assert 'family_child_profiles' in tables
        assert 'family_device_sessions' in tables
        assert 'family_setup_authorizations' in tables
        with engine.connect() as connection:
            assert connection.execute(text('select version_num from alembic_version')).scalar_one() == '0012'
    finally:
        engine.dispose()


def test_migrations_render_postgresql_sql_without_connecting():
    env = {**os.environ, 'DATABASE_URL': 'postgresql+psycopg://example:example@localhost/test'}
    result = subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head', '--sql'], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert 'CREATE TABLE guardian_authorizations' in result.stdout
    assert 'CREATE TABLE monitoring_consents' in result.stdout
    assert 'CREATE TABLE privacy_audit_events' in result.stdout
    assert 'CREATE TABLE api_rate_limits' in result.stdout
    assert 'CREATE TABLE synthetic_deleted_batches' in result.stdout
