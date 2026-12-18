# IMPULSO production roadmap

Status: [x] complete, [~] in progress, [ ] not started

| Phase | Scope | Status |
|---|---|---|
| 0 | Foundation: configuration, UTC timestamps, migrations, production boundaries, dependency hygiene, CI | [~] |
| 1 | Gym and member profiles, onboarding, verification, and approval workflows | [ ] |
| 2 | Plans, subscriptions, payment ledger, invoices, and reconciliation | [ ] |
| 3 | Notifications, delivery outbox, preferences, and retry handling | [ ] |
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
- The simulated membership checkout has been disabled; no membership or payment is created until a real provider integration is implemented.
- Runtime and developer dependencies are separated. CI is configured for fresh migrations and upgrades from the previous head with legacy gym-flow tables present; its PostgreSQL jobs have not yet run in this environment.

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
- CI passes on main (merge commit fd6eabb). Open items: lint/type-check in CI, security headers and CSP, rate limiting, template leftovers.
