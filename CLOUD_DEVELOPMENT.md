# Synthetic cloud development only

The `/api/v1` cloud endpoints are disabled by default. They are available only
when both `FIRASAH_ENV=development` and `FIRASAH_CLOUD_MODE=synthetic` are
set and `SECRET_KEY` is configured. Only `example.com` accounts are accepted;
the usage endpoint accepts two fixed fictional fixtures. Do not enter or
upload real child information. A synthetic pairing is not evidence of
guardianship or consent. The legacy device-activity ingestion path is blocked.

Apply the non-destructive Alembic migrations with `alembic upgrade head` to an
isolated development database before using these endpoints. The prototype has
been tested with SQLite only. PostgreSQL migrations, concurrent transactions,
rate limits, token reuse handling, operational logging, data retention,
verified guardian authorization, production device enrollment, and security
review remain incomplete. Do not expose this development service publicly.

The application rejects SQLite when `FIRASAH_ENV=production`; this check is
not a production-readiness guarantee. The mobile apps now offer a separate
synthetic connected-development screen with secure token storage. Android
usage and conversations are not uploaded. With explicit fictional-category
consent, Android WorkManager schedules network-constrained fixture retry;
Android controls its timing. HTTPS deployment, production authorization, and
notifications have not been implemented. The offline features remain
available. `GUARDIAN_AUTHORIZATION.md` describes the unimplemented production
authorization gate.
