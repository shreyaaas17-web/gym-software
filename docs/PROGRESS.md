# IMPULSO production roadmap

## Where we are (2026-12-21)

```
[########----------------]  4 of 12 phases done (33%)
```

- **Done (4):** Phase 0 Foundation, Phase 1 Profiles and approvals, Phase 2 Payments, Phase 3 Notifications
- **Next:** Phase 4 Offers, referral attribution, and campaign reporting
- **Pending (8):** Phases 4 to 11, done one by one in order

### Phase 3 checklist

- [x] Fix push notifications (`send_multicast` was removed in firebase-admin 7)
- [x] Delivery outbox
- [x] Retry handling
- [x] User notification preferences
- [x] Tests pass and CI is green

Status: [x] complete, [~] in progress, [ ] not started

| Phase | Scope | Status |
|---|---|---|
| 0 | Foundation: configuration, UTC timestamps, migrations, production boundaries, dependency hygiene, CI | [x] |
| 1 | Gym and member profiles, onboarding, verification, and approval workflows | [x] |
| 2 | Plans, subscriptions, payment ledger, invoices, and reconciliation | [x] |
| 3 | Notifications, delivery outbox, preferences, and retry handling | [x] |
| 4 | Offers, referral attribution, and campaign reporting | [ ] |
| 5 | Events, registrations, ticket inventory, and check-in | [ ] |
| 6 | Membership lifecycle, attendance, and operational reporting | [ ] |
| 7 | Fitness plans, workout history, and member-facing experiences | [ ] |
| 8 | Gym-owner operations, staff access, and payout controls | [ ] |
| 9 | Admin controls, auditability, and support workflows | [ ] |
| 10 | Security, privacy, accessibility, and performance hardening | [ ] |
| 11 | Deployment, monitoring, backups, and release readiness | [ ] |

## Phase 0 notes

- Production requires PostgreSQL, explicit CORS origins, and explicit allowed hosts.
- Schema changes are applied with Alembic; application startup does not create tables or seed demo data.
- Timestamp values are normalized to aware UTC in application code and ORM results.
- Demo rows are tagged and excluded from production ORM reads. The seed script refuses production and requires `SEED_USER_PASSWORD`.
- Gym-membership and platform subscription checkout use Razorpay test credentials by default; payment activation depends on server-side provider verification rather than browser claims.
- Runtime and developer dependencies are separated. CI is configured for fresh migrations and upgrades from the previous head with legacy gym-flow tables present; its PostgreSQL jobs have not yet run in this environment.
- Separate follow-up task: reduce the existing Mypy debt under `mypy-baseline.json`. The blocking CI check pins Mypy 1.14.1, compares normalized diagnostic counts (including duplicate counts), ignores source line numbers, and fails on incomplete/crashed runs. At baseline creation, `mypy app` reported 725 errors in 67 of 130 source files: `assignment` 294, `arg-type` 288, `var-annotated` 86, `union-attr` 12, `call-overload` 11, `call-arg` 7, `index` 7, `operator` 4, `import-untyped` 4, `return-value` 3, `dict-item` 3, `misc` 2, `attr-defined` 1, `list-item` 1, `typeddict-item` 1, and `method-assign` 1. Most remaining model errors arise from legacy SQLAlchemy `Column` declarations.

## Phase 1 progress

- Done: member profile API and onboarding screen. New table `member_profiles` (migration `b7d3e5a1c9f2`), `GET/PUT /api/v1/member/profile`, and onboarding status for phone, emergency contact, and accepted terms.
- Done: gym registration, owner verification applications, and admin approve/reject (`gymflow.py`, `admin_verifications.py`) were already present. Added owner-scoped gym profile completeness checks and dashboard guidance; owners can edit profiles regardless of approval status.
- Phase 2 now requires members to complete onboarding before initializing or verifying a membership purchase.
- Verified: `python -m alembic heads` reports one head (`9596c288872f`); `python -m ruff check .` passes; `python -m pytest -q` passes (26 tests).

## Phase 2 progress

- Existing: subscription tiers, active/pending subscription state, payment ledger, and signed-webhook/admin reconciliation flows.
- Added: checkout and server-side verification require completed member onboarding. A member must complete onboarding before buying a membership.
- Added: immutable invoice records are issued with successful server-verified payments or signed payment webhooks; members can view only their own invoices.
- Member subscription checkout now uses Razorpay test credentials in INR. Orders are created server-side; the server verifies the checkout signature and fetches the payment to validate captured status, amount, and currency before activating a subscription or issuing an invoice. Razorpay webhooks use their separate signing secret and repeated events do not create duplicate payments or invoices.
- Paystack payout code and records are retained, but `PAYSTACK_PAYOUTS_ENABLED=false` by default. Payout initiation/approval/processing, owner destination changes, transfer webhooks, and transfer-provider verification refuse clearly while disabled; historical payout reads and legacy Paystack payment records remain available. Safe local disable/cancel actions remain available. No payout is marked paid by the Razorpay member-payment flow.
- Pending: owner payouts via Razorpay Route or RazorpayX.
- Payment tests use dummy credentials and mocked provider responses. No live payment keys or provider calls were used.
- Not done: member self-service subscription cancellation/renewal and automated recurring charges remain future work.
- Verified: `python -m alembic heads` reports one head (`4c74b9a2c6e1`); `python -m ruff check .` passes; `python -m pytest -q` passes (48 tests).

- Gym "Join" uses Razorpay test checkout with server-side plan pricing, completed onboarding, payment and webhook verification, duplicate-payment protection, and one membership and invoice per payment.

## Phase 3 progress

- Done: FCM now uses `send_each_for_multicast`, JSON-encodes dictionary/list/boolean data values, omits null data, sends batches of at most 500 tokens, and returns per-token outcomes while preserving partial successes across batch errors.
- Done: notification creation and per-device push outbox rows commit together. API requests enqueue only; `app.workers.notification_outbox` claims deliveries and sends them outside the request. PostgreSQL uses `FOR UPDATE SKIP LOCKED`; SQLite claims with a conditional atomic update. Expired processing leases are reclaimed after a worker crash.
- Done: worker claims one delivery at a time, verifies and renews its ownership immediately before sending, and commits each delivery outcome before claiming another. Failed sends use exponential backoff (30 seconds doubling to a one-hour cap), with five maximum attempts; invalid or missing/inactive tokens fail immediately and invalid FCM tokens are deactivated. Push-disabled outcomes release the row without consuming attempts. `delivered_at` is set only after a successful send.
- Done: user notification preferences are stored in an additive `notification_preferences` table and exposed at authenticated `GET/PUT /api/v1/notifications/preferences`; both push and email default to enabled. Broadcasts load preferences in one query. Push-disabled users still receive the in-app notification but no new push is queued, and the worker cancels already-queued pushes after a preference change.
- Verification/account emails remain direct and ignore notification preferences. No optional email notification flows exist yet; none were added, and `email_enabled` is stored for future optional email notifications.
- Worker usage, locally: from the project root, run `python -m alembic upgrade head`, then `python -m app.workers.notification_outbox` for continuous polling. Use `python -m app.workers.notification_outbox --once` to process one batch and exit.
- Worker usage, production: run `python -m app.workers.notification_outbox` as a separate supervised process/container with the API's application environment and database configuration. PostgreSQL row locking allows multiple worker instances.
- Verified Step 2: `python -m ruff check .` passes; `python -m pytest -q` passes (54 tests); `python -m alembic heads` reports one head (`e7b6c4a9d2f1`).
- Verified Step 3: `python -m ruff check .` passes; `python -m pytest -q` passes (63 tests).
- Verified Step 4 and Phase 3 gate: Alembic reports one head; Ruff passes; pytest passes (79 tests). CI run 28 passed all jobs, including the blocking Mypy baseline check. Existing Mypy debt remains tracked separately and does not mask new diagnostics.

## Phase 2 close-out (2026-12-21)

- Checkout merged into main (160b58f); CI passes on main (run #21).
- Razorpay test mode: failed payment created no membership; successful payment added the gym to My gyms.
- Deferred: cancel/renewal to Phase 6, owner payouts to Phase 8, recurring charges to after launch.

## Planned schema evolution

Phase 0 adopts the existing `gym_plans`, `gym_memberships`, and `gym_approvals`
tables through Alembic rather than relying on startup `create_all()`. Later
phases will extend existing users, gyms, subscriptions, payments, and audit
records, and add durable payment/invoice records, a notification outbox and
preferences, offer/referral attribution, and event/ticket inventory. Each phase
must preserve existing data through additive, reviewed migrations.

## Phase gate

Complete and validate one phase before starting the next. Record implementation
decisions and verification commands before advancing.
- CI passes on main (merge commit fd6eabb).

## Phase 0 close-out

Open items from the previous review, now addressed in code:

- Security headers and CSP: one middleware (`app/middleware/security_headers.py`) sets every response header. The CSP is enforced; it was already enforced by `RequestContextMiddleware`, which also sent a duplicate report-only policy that is now gone. HSTS is added in production.
- Rate limiting: `app/middleware/rate_limit.py`, per client IP and in memory per worker. POSTs under `/api/v1/auth/` get 20/min and everything else 300/min. Static files, health checks, webhooks and CORS preflights are exempt. Tune with `RATE_LIMIT_*` and `TRUST_PROXY_HEADERS` (see `.env.example`). Move the counters to Redis before running several workers.
- Lint and type-check: `ruff check .` is blocking. The `typecheck` job is blocking on new Mypy diagnostics using a pinned-version multiset baseline; existing debt remains tracked separately. Broader ruff rules (unused imports, style) remain debt for Phase 10.
- Template leftovers: `frontend/index.html` has no placeholder content or inline scripts; only "(template)" comments remain. The other frontend files were not audited.

These changes were written without running the test suite. Phase 0 stays [~] until both commands pass:

```powershell
ruff check .
python -m pytest -q
```

Then push and confirm both PostgreSQL CI jobs are green, and mark Phase 0 [x].
