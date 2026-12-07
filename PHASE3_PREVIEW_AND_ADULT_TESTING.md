# Isolated Preview and adult-developer testing

Do not use production credentials or real child data for these instructions.
The checked-in backend still restricts cloud fixtures and does not establish
verified guardianship. Gemini tools here are separate local adult developer
experiments, never mounted as child-facing routes.

## Neon migration

In Neon, verify `hisn-preview-test` is branch `br-small-flower-bbhm47i8` and
that the `main` branch has a different ID and endpoint. Obtain the Preview
branch connection string through a secure local mechanism; do not paste it into
source code, terminal history, logs, or chat. Make these process environment
variables available to the shell:

* `HISN_PREVIEW_DATABASE_URL`: connection for the isolated test branch.
* `HISN_PREVIEW_NEON_ENDPOINT`: that branch's endpoint ID (pooled or unpooled).
* `HISN_PRODUCTION_NEON_ENDPOINT`: the different Production endpoint ID.
* `HISN_EXPECTED_PREVIEW_BRANCH_ID`: the verified Preview branch ID.
* `HISN_CONFIRMED_MAIN_BRANCH_DIFFERENT=1`: only after checking Neon.

From this backend directory with dependencies installed:

```powershell
python preview_db.py
python preview_migrate.py
$env:HISN_RUN_PREVIEW_POSTGRES_TESTS = '1'
python -m pytest postgres_tests/test_fictional_cloud.py -q
```

The migration wrapper checks the Neon hostname and distinct endpoint IDs,
requires verified TLS, checks the branch ID and revision 0005–0011, and runs
Alembic on the same connection. Do not use plain `alembic upgrade head` unless
the target and isolation have been independently verified: Alembic reads
`DATABASE_URL`, which can otherwise point to Production. The PostgreSQL tests
use fictional accounts and check revision 0011; no test is evidence of real
guardian verification. `preview_db.py` only reports counts and connectivity.

## Protected Vercel Preview

For the existing `hisn-api` project, set the following **Preview-only**
environment variables in Vercel without changing Production: `DATABASE_URL`
to the verified Preview Neon connection, `SECRET_KEY` to a strong independent
secret, `FIRASAH_ENV=development`, `FIRASAH_CLOUD_MODE=synthetic`, and
`HISN_SYNTHETIC_PREVIEW=1`. If exercising the fictional cleanup endpoint, also
set a separate strong `HISN_PREVIEW_CLEANUP_TOKEN` and optionally
`HISN_SYNTHETIC_RETENTION_DAYS`. Preview's `VERCEL_ENV` is supplied by Vercel.
Confirm branch-scoped environment settings and deployment protection before
deploying the feature branch. Never expose the cleanup token or protection
bypass to Flutter or source control. Deploy a Preview, check health and the
fictional integration tests, and leave Production untouched.

The cleanup endpoint requires an external scheduler allowed to invoke the
protected Preview deployment. `python retention_scheduler.py` reads
`HISN_PREVIEW_RETENTION_URL`, `HISN_PREVIEW_CLEANUP_TOKEN` and, if required,
`HISN_PREVIEW_PROTECTION_BYPASS`. Schedule that command in a separately
authorized environment with those secrets; none is configured here. Do not
enable a Production cron for this test.

## Fictional notifications

The parent app polls authorized fictional notification history and uses native
Android notifications. Polling is inexact and may be delayed by Android. The
old Firebase device table remains in migration history for non-destructive
compatibility, but Firebase registration and sending are no longer used.
Apply migrations through 0011 to the isolated test branch before using cloud history
or parent-owned fictional profiles. Existing independent child accounts remain
unchanged; these profiles are not linked to devices or guardian verification.

## Protected adult Gemini text smoke test

For Preview only, configure `GEMINI_API_KEY`, `HISN_ADULT_GEMINI_PREVIEW=1`
and a separate randomly generated `HISN_ADULT_DEVELOPER_TOKEN` of at least 32
characters. Deploy behind Vercel deployment protection. The POST endpoint
`/api/v1/dev/adult-gemini-smoke` requires the separate token in the
`X-Adult-Developer-Token` header and accepts only `{"language":"en"}` or
`{"language":"ar"}`; it sends a fixed adult-developer greeting rather than
arbitrary content. Keep both tokens outside source, shell history and logs.
It is disabled outside Preview and is not reachable through HISN child UI.
No real-provider response has yet been verified. The endpoint's persistent
rate limiter needs the migrated test database.

## Local Gemini Live experiment

On a private adult-developer workstation with microphone and speakers:

```powershell
python -m pip install -r adult_testing/requirements-live.txt
$env:HISN_ADULT_AI_TEST = '1'
# Set GEMINI_API_KEY securely in the process environment; never commit it.
python -m adult_testing.live_audio
```

Press Start explicitly; microphone access starts only after connecting. End
stops the streams; closing the window requests termination. The provider uses
automatic voice activity detection and interruption events. `HISN_GEMINI_LIVE_MODEL`
can override the default documented model if the account has access. The tool
does not persist audio and has a ten-minute maximum session. It requires local
device permission and a valid provider key; it is not a child-facing service.
Connection failures must be retried manually. Speaker routing is controlled by
the operating system; the application supplies speaker mute, not device routing.
