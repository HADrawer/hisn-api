# HISN API deployment preparation

This repository is a development prototype. Do not expose `main:app` publicly or use real child data. The Vercel project is configured to skip automatic builds pending the security review described in `CLOUD_DEVELOPMENT.md` and `GUARDIAN_AUTHORIZATION.md`.

For future isolated Neon testing, create a dedicated PostgreSQL database and configure `DATABASE_URL` in authorized secret storage using the `postgresql+psycopg://` scheme; `psycopg` is the installed driver. Never commit connection strings. Configure `SECRET_KEY` (a unique strong secret) and `FRONTEND_ORIGIN` in secret storage as appropriate. Production configuration requires `FIRASAH_ENV=production`, PostgreSQL and a strong `SECRET_KEY`, and explicitly forbids synthetic cloud mode. These checks do not make the service production-ready.

Before testing migrations against the isolated database, back up the target database, verify that it contains no real child data, install `requirements.txt`, and run `alembic upgrade head` from this directory with `DATABASE_URL` configured. PostgreSQL migration and concurrency compatibility are not yet verified. Run the test suite and security checks against the isolated environment before considering deployment. Do not run migrations against an existing production database without reviewing them.

Real guardian verification, consent, retention/deletion, rate limiting, authorization, device security, and end-to-end PostgreSQL testing remain required. Keep the existing usage-data restrictions in place.
