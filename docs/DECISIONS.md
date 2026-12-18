# Phase 0 decisions

## Database schema ownership

Alembic is the production schema authority. FastAPI startup no longer runs
`Base.metadata.create_all()` or inserts default gym plans. Existing runtime
gym-flow tables are adopted additively by migration `a6b27f4c9d10`; deployment
must run `alembic upgrade head` before starting the application.

## UTC timestamps

Application timestamps use `utc_now()`. ORM timestamp columns use a shared
type that binds UTC values and restores timezone awareness for SQLite results.
The new migration converts legacy PostgreSQL naive timestamps as UTC.

## Production and demo data

Production rejects SQLite and wildcard CORS/host settings. Seed data is marked
with `is_demo` and filtered from production ORM queries. Seeding is disabled in
production and requires an operator-provided `SEED_USER_PASSWORD`.

The simulated gym checkout has been removed. The endpoint returns HTTP 503
until a real payment provider flow is implemented; it does not create a
successful payment or an active membership.

## Authentication and email

Email verification remains opt-in (`REQUIRE_EMAIL_VERIFICATION=false` by
default), preserving the existing no-SMTP signup behavior. Do not enable the
setting in production until delivery, retries, and account-recovery behavior
have been configured and tested.

## Dependencies and validation

`requirements.txt` contains runtime dependencies; `requirements-dev.txt` adds
tests and developer database tools. Psycopg 3 is the only PostgreSQL driver and
PyJWT is the only JWT implementation. CI validates a fresh PostgreSQL migration
and an upgrade with legacy gym-flow tables.

## Deferred schema domains

Payment ledger/invoices, notification outbox/preferences, offers/referrals,
and events/tickets remain later-phase schema work. They must be delivered with
additive migrations and explicit tests for data preservation and idempotency.
