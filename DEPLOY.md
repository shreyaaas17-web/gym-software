# Deployment and operations

## Recommended host

Use Azure Container Apps for the API and two independent worker containers, with
Azure Database for PostgreSQL Flexible Server for durable data. Keep credentials
in Container Apps secrets or Key Vault references; do not copy `.env` into an
image or commit it. This is a recommendation only; no Azure resources were
created or deployed.

The API rate limiter is process-local. Start with one API replica; add a shared
rate-limit store before scaling API replicas or worker processes that serve
requests. Notification outbox deliveries use PostgreSQL row claims, so the
notification worker can be scaled independently after load testing.

## Local Compose smoke test

From the repository root, copy the example only if a local `.env` does not
already exist, then fill the required app credentials and a local PostgreSQL
password. Keep `.env` untracked:

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://localhost:8000/api/v1/health/ready
docker compose logs -f api notification-worker checkout-reconciliation-worker
```

Compose runs `alembic upgrade head` as a one-off dependency before starting
the API and workers. For an explicit migration run:

```powershell
docker compose run --rm migrate
```

The two long-running workers are:

```text
python -m app.workers.notification_outbox
python -m app.workers.offer_reservations
```

The notification worker drains push deliveries from the outbox. The checkout
reconciliation worker checks expired offers, referral-credit and event-ticket
reservations, and applies expired referral credits. Each worker has a database
health check; the API uses the database readiness endpoint. `docker compose
down` preserves the local PostgreSQL volume; do not add `-v` unless you intend
to delete local data.

## Production release sequence

1. Build the `Dockerfile` image in CI and publish it to a private registry.
2. Provision PostgreSQL with private networking and TLS. Configure automated
   backups and point-in-time recovery before accepting user data.
3. Inject `DATABASE_URL`, signing keys, provider credentials, and exact
   `CORS_ORIGINS` / `ALLOWED_HOSTS` through the host's secret/configuration
   service. Set `ENVIRONMENT=prod`; do not use wildcard origins or hosts.
4. Run `python -m alembic upgrade head` once as a release job using the new
   image. Do not run migrations independently in each API replica.
5. Start the API with `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
   Configure readiness at `/api/v1/health/ready` and liveness at
   `/api/v1/health/live`.
6. Start one supervised instance of each worker command above. Restart workers
   on exit and alert on unhealthy database probes, repeated worker errors, or
   an increasing outbox backlog.
7. Keep `RAZORPAY_TEST_MODE_ONLY=true` and
   `PAYSTACK_PAYOUTS_ENABLED=false`. Payment webhooks must use the configured
   HTTPS callback URL and the matching webhook secret. Phase 8 payout approval
   only records a decision; it does not transfer money.

The `/api/v1/health/` compatibility endpoint reports API and database status.
Use `/ready` for database readiness and `/live` for process liveness so a
database outage does not cause the orchestrator to continuously restart a
healthy API process. Worker health checks run
`python -m app.workers.healthcheck`; a stopped worker is restarted by its
supervisor.

## Backup and restore

Use the managed PostgreSQL automated backup/PITR as the primary recovery path.
Also take periodic encrypted logical backups, keep them outside the database
host, restrict access, and regularly test a restore to an isolated database.
Use password prompts or a protected PostgreSQL credential file; never place a
database password in command arguments or shell history.

Example PowerShell commands for a custom-format backup and an isolated restore:

```powershell
$env:PGHOST = "<database-host>"
$env:PGUSER = "<backup-user>"
$env:PGDATABASE = "<database-name>"
pg_dump --format=custom --file=.\impulso-backup.dump
createdb impulso_restore_test
$env:PGDATABASE = "impulso_restore_test"
pg_restore --no-owner --dbname=$env:PGDATABASE .\impulso-backup.dump
```

`pg_dump` and `pg_restore` prompt for credentials when required. Verify the
restored schema with `alembic current`, run the test suite against the isolated
database, and check critical records before considering the backup usable.
Never test restores against production data.
