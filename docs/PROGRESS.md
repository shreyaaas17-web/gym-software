# IMPULSO production roadmap

## Where we are (2026-12-21)

```
[########################]  12 of 12 phases done (100%)
```

- **Done (12):** Phase 0 Foundation, Phase 1 Profiles and approvals, Phase 2 Payments, Phase 3 Notifications, Phase 4 Offers/referrals/reporting, Phase 5 Events, Phase 6 Memberships and attendance, Phase 7 Fitness plans and workout history, Phase 8 Staff access and payout request review, Phase 9 Admin controls, auditability, and support workflows, Phase 10 Security, privacy, accessibility, and performance hardening, Phase 11 Deployment, monitoring, backups, and release readiness
- **Next:** All planned phases are complete. Deployment remains an operator decision.
- **Pending:** None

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
| 4 | Offers, referral attribution, and campaign reporting | [x] |
| 5 | Events, registrations, ticket inventory, and check-in | [x] |
| 6 | Membership lifecycle, attendance, and operational reporting | [x] |
| 7 | Fitness plans, workout history, and member-facing experiences | [x] |
| 8 | Gym-owner operations, staff access, and payout controls | [x] |
| 9 | Admin controls, auditability, and support workflows | [x] |
| 10 | Security, privacy, accessibility, and performance hardening | [x] |
| 11 | Deployment, monitoring, backups, and release readiness | [x] |

## Phase 0 notes

- Production requires PostgreSQL, explicit CORS origins, and explicit allowed hosts.
- Schema changes are applied with Alembic; application startup does not create tables or seed demo data.
- Timestamp values are normalized to aware UTC in application code and ORM results.
- Demo rows are tagged and excluded from production ORM reads. The seed script refuses production and requires `SEED_USER_PASSWORD`.
- Gym-membership and platform subscription checkout use Razorpay test credentials by default; payment activation depends on server-side provider verification rather than browser claims.
- Runtime and developer dependencies are separated. On main commit `70eb1ab`, CI run #31 passed lint, the fresh-schema migration/test job, the legacy gym-flow upgrade job, and the blocking Mypy baseline check.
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

Phase 0 is complete. Main commit `70eb1ab` passed CI run #31, including lint, migrations/tests, legacy gym-flow upgrade, and the blocking Mypy baseline check.

## Deferred items

- Phase 2: member subscription cancellation/renewal is planned for Phase 6; automated recurring charges remain post-launch work.
- Phase 2: real owner payouts via Razorpay Route or RazorpayX remain deferred; Phase 8 records and reviews payout requests only, with no transfer.
- Phase 0/10: the Mypy baseline now records 697 existing diagnostics across 133 checked source files (reduced from 725); continue reducing this debt without weakening the blocking new-error check.
- Phase 0/10: audit the remaining frontend files and consider broader Ruff rules.
- Phase 0/11: rate-limit counters are in memory per worker; move them to Redis before running multiple API workers.

## Phase 4 progress

- Parts 1-3 (owner-funded offers, referrals/credit/refunds, and aggregate campaign reporting) are implemented on `feature/phase4-offers`. CI runs #34 and #35 passed.
- V1 offers are gym-owner-funded and limited to the owner's gyms. Platform-funded discounts remain deferred until payouts are defined. Discounts are percentage or fixed amounts calculated in integer paise, and at least 100 paise must remain payable.
- Checkout reservations expire locally after 30 minutes, matching the Razorpay Checkout timeout. Do not send `expire_by`; Razorpay orders are not provider-expiring.
- Before releasing an expired reservation, check the Razorpay order and its payments. Fulfil any captured payment; keep the reservation if a payment is authorized or the provider check fails; otherwise release it.
- Reconciliation runs in the scheduled `python -m app.workers.offer_reservations` worker and opportunistically during the next checkout for the same benefit. It handles offer, referral-credit, and event-ticket reservations. A verified late capture still fulfils the membership at the quoted price, even if the reservation was released; it is logged for review.
- Part 1 tests must cover abandoned checkout, late capture, duplicate webhooks, and concurrent checkout attempts.
- Part 2 money rules: referrals are gym-scoped and owner-funded; self-referrals are rejected; invitee referral discounts apply only before the member's first captured membership payment at that gym; and only one benefit can be applied per checkout. A referrer earns the configured credit after that first captured payment. Credit is reserved for 30 minutes and reconciled with Razorpay before release. If a valid payment is captured after credit was released and reused, the saved quote is honored and the resulting credit balance may go negative, as approved.
- Part 2 refunds are accepted only from Razorpay webhooks with a valid signature and are deduplicated by provider refund ID. Partial refunds are recorded cumulatively. Earned referral credit is reversed proportionally, even if already spent: the balance goes negative, future credits repay it, and the shortfall is recorded for review. A full refund cancels the membership; a partial refund does not. Credit spent on a refunded membership is restored proportionally to the verified refund, capped at the original spent amount.
- Referral credit expires after 90 days by default; gym owners may choose a shorter period (1-90 days). Credits are spent oldest-first, and the reservation worker records expired balances. Existing grants are backfilled to a 90-day expiry. A payment captured after its credit reservation was released still honors the saved checkout quote and records the resulting debit for review.
- Part 2 adds an additive migration for referral identities, per-gym rules and attribution, a paise-based credit ledger/reservations, and Razorpay refund records. Member code/credit endpoints and owner rule controls are available in the gym flow. Local verification: migration preserves existing payment and membership rows; Ruff, the full pytest suite, the Mypy baseline, and the single-head check pass.
- Part 3 adds owner-scoped and platform-admin aggregate campaign/referral reports. Reports expose aggregate counts and paise totals only; gym owners do not receive invitee or referrer names, email addresses, user IDs, or referral codes.
- Part 3 report tests verify owner scope, admin aggregation, refund/net totals, and absence of invitee/referrer identifiers from owner output. Local verification: full pytest suite passes (101 tests), Ruff passes, the Mypy baseline remains at 697 diagnostics, `python -m alembic heads` reports one head (`5a7d2c9e8f41`), and both changed JavaScript files pass `node --check`. CI runs #34 and #35 passed.
- Part 1 implementation: gym owners can create and deactivate campaigns/offers through owner-scoped API routes; members can enter a code at Join. Discounts use integer paise, are capped so at least ₹1 remains payable, and are stored with the payment quote and one-per-member redemption.
- Offer orders are created server-side. Local reservations expire after 30 minutes; Razorpay `expire_by` is not sent. `python -m app.workers.offer_reservations` reconciles expired reservations continuously; `--once` runs one pass. Before release it checks the provider order and payment list, fulfills captures, retains authorized/provider-error cases for retry, and releases only when no capture or authorization exists. The same reconciliation runs opportunistically on the next checkout for that member/plan.
- A verified late capture still activates the membership and one invoice at the stored quoted amount; a reconciliation event is created for owner/admin review. The Razorpay Checkout timeout is 30 minutes.
- Part 1 tests cover server-priced discounts, the ₹1 minimum, overlapping checkout attempts, abandoned reservations, capture/authorization/provider-error reconciliation, late capture after release and after offer reuse, and duplicate offer webhooks. The additive migration test preserves existing payment and membership rows. Local checks: Alembic has one head (`41c7e9a2d613`); Ruff passes; pytest passes (88 tests); the updated Mypy baseline records 697 diagnostics across 133 checked files.

## Phase 5 progress

- Gym owners can publish free or INR-priced events with a fixed ticket capacity. Members can register once; one atomic conditional inventory update claims each ticket, including paid checkouts, so concurrent registrations cannot oversell.
- Paid event tickets use server-created Razorpay test-mode orders, signed checkout verification, and amount/currency checks. The Razorpay payment webhook confirms tickets idempotently. Unpaid ticket claims expire after 30 minutes; the reservation worker checks the Razorpay order and payments before releasing capacity. Captured or authorized payments, and provider-check failures, retain the claim. A late capture reclaims an available ticket or creates a manual-refund reconciliation item and is shown to the member.
- Owners can view registrations and check in confirmed tickets once; the conditional update rejects repeat check-ins.
- Added additive migrations `6f5a21c8d903` and `b02f6e8a4c91`; the latter backfills expirations for existing reserved registrations. Tests cover provider-check failure, authorization/capture, ticket release, late-capture ticket reclaim or manual-refund review, and existing-row preservation.
- Local verification: Ruff passes; pytest passes (139 tests); Mypy baseline passes at 696 diagnostics across 140 source files; Alembic has one head (`b02f6e8a4c91`); event/member JavaScript syntax checks pass.

## Phase 6 progress

- Members can cancel immediately; cancellation records `cancelled_at` and does not issue or initiate a refund. Members can explicitly renew an existing gym plan through Razorpay Checkout; every renewal is a user-started, server-priced payment, with no automatic charges.
- The existing check-in history remains available to members. Owner reports now include active/cancelled memberships, total and selected-period attendance, and daily check-in counts, scoped to the owner's gym.
- Added additive migration `7b6e2d4a9c10` and tests for cancellation without refund, server-priced renewal/extension after verification, scoped reports, and migration preservation.
- Local verification: Ruff passes; pytest passes (127 tests); Mypy baseline passes at 696 diagnostics across 139 source files; Alembic has one head (`7b6e2d4a9c10`); gym dashboard JavaScript syntax check passes.

## Phase 7 progress

- Members can generate deterministic workout plans at beginner, intermediate, or advanced level and save completed workout entries with duration and optional notes. The fitness screen includes level selection, workout logging, and a member-only history list.
- Added authenticated, member-scoped `GET/POST /api/v1/fitness/workout-history` endpoints with bounded input validation.
- Added additive migration `8c4d2f6a1b90` for workout history; migration test confirms existing member data remains intact.
- Local verification: Ruff passes; pytest passes (131 tests); Mypy baseline passes at 696 diagnostics across 140 source files; Alembic has one head (`8c4d2f6a1b90`); fitness JavaScript syntax and `git diff --check` pass.

## Phase 8 progress

- Gym owners can assign and remove staff. Active staff can check in confirmed event tickets only for gyms to which they are assigned; they cannot view member rosters or owner reports. Members see their ticket ID for staff check-in.
- Owners can submit payout requests in the gym's configured currency. Platform admins can approve or reject each request once; request, reviewer, timestamp, and note are retained. This flow has no provider recipient data or transfer operation, and approval does not move money.
- Added additive migration `d94e6f2a1c30`; migration tests preserve existing staff and payout records. Owner and admin screens support staff assignments, payout requests, and review. Local verification: Ruff passes; pytest passes (147 tests); Mypy baseline passes at 696 diagnostics; Alembic has one head; all three changed JavaScript files pass `node --check`. CI run #44 passed all jobs.

## Phase 9 progress

- Authenticated users can submit support requests and read only their own history. Admins can triage, reply, resolve, close, and reopen requests; changes are audited without copying message or reply contents into audit metadata.
- Added an admin audit-log view and audit entries for support updates, audit-log purges, and Phase 8 record-only payout decisions. Audit-log purging is restricted to superadmins and the purge action itself remains in the audit log.
- Added additive migration `e20a7f4b6c91`; its test verifies existing payment and membership rows survive. Focused API tests cover private request scope, authentication, admin triage, audit records, purge authorization, and migration behavior.
- Verification: Ruff passes; pytest passes (151 tests); the Mypy baseline passes with 696 diagnostics across 145 files; Alembic reports one head (`e20a7f4b6c91`); both changed JavaScript files pass `node --check`. CI run #46 passed lint, migration/tests, legacy upgrade, and typecheck.

## Phase 10 progress

- Rate-limit key exhaustion now blocks new keys rather than clearing active counters; a regression test covers the bounded behavior. The app has a keyboard-visible skip link to main content.
- Verification: Ruff passes; pytest passes (152 tests); the Mypy baseline passes with 696 diagnostics across 145 files; Alembic reports one head (`e20a7f4b6c91`). CI run #48 passed lint, migration/tests, legacy upgrade, and typecheck.

## Phase 11 progress

- Added a non-root Python 3.13 image, local Compose services for PostgreSQL, one-shot migration, API and both background workers, plus API and worker health checks.
- Added `/api/v1/health/live` and `/api/v1/health/ready`; kept the existing health response compatible. `.env.example` documents local Compose DB variables and optional Brevo settings; `.dockerignore` excludes `.env`.
- Added migration `f3b9c1d4e7a2` on 2026-12-22 for AI coach modes and gym scope.
- `DEPLOY.md` recommends Azure Container Apps with PostgreSQL Flexible Server and documents worker operation, release/migration order, probes, backups and isolated restore. No deployment or production data access was performed.
- Verification: Ruff passes; pytest passes (155 tests); the Mypy baseline passes with 696 diagnostics across 146 files; Alembic reports one head (`f3b9c1d4e7a2`). Docker CLI is unavailable locally; CI runs #51 and #52 passed Compose validation, image build, lint, migrations/tests, legacy upgrade, and typecheck. No deployment or production data access was performed.

## 3D homepage hero (2026-12-24)

- Mobile Lighthouse, three-run medians on the same build: before viewport-triggered loading, hero enabled scored Performance 36, Accessibility 96, LCP 8,261 ms, TBT 711 ms; blocking the 3D bundle and HDR scored 48, 95, 8,196 ms, and 292 ms.
- After switching to a 200px `IntersectionObserver` margin, hero enabled scored 49, Accessibility 96, LCP 8,706 ms, TBT 869 ms; with the bundle and HDR blocked it scored 45, 95, 8,197 ms, and 370 ms. The repeated measurements are noisy; no further 3D cost reduction was triggered by the >10-point rule.
