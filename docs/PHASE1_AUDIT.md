# Phase 1 audit - IMPULSO gym platform

Audit scope: Phase 1 only. Current app/API state was inspected and exercised against the configured database using the seeded test accounts. No secrets or live payment credentials were included in this report.

## Summary

- OpenAPI inventory: 153 REST operations plus the documented `/ws/chat` WebSocket route (154 operations including the WebSocket documentation entry).
- Read-only route sweep: 62 GET operations exercised; status results: 200: 50, 403: 3, 404: 9.
- Seeded login checks: member, gym owner and admin sign-in succeeded. Role-specific member summary/subscription, owner gyms/verification, admin gym list, and workout planner endpoints responded.
- The three GET 403s are expected with the supplied fixtures: two dietician-only routes have no seeded dietician account, and admin-invite listing requires a higher admin role.
- Seed reset completed: 1 admin, 25 approved owners, 323 members, 25 gyms, 3,235 check-ins and 323 ratings.
- `python -m py_compile app/main.py app/crud/gym_qr_code.py seed.py` passed. No project-owned pytest suite was found; pytest is not installed in the project virtual environment.
- Startup remains healthy; Firebase push is disabled because its optional credentials are not configured, and Pydantic emits a non-fatal `orm_mode` to `from_attributes` deprecation warning.
- The two pure workout-planner POST operations were exercised. State-changing routes and routes that call payment, identity, media or push integrations were inventoried but not invoked against Neon or live providers; their write paths need a disposable test database/provider sandbox.

## Confirmed backend defects fixed

1. `member`, `owner` and `planner` routers existed but were not mounted by `app/main.py`; their routes returned 404. Registered them under `/api/v1/member`, `/api/v1/owner` and `/api/v1/planner` without altering existing paths.
2. `GET /api/v1/gyms/{gym_id}/qr` called a nonexistent CRUD function and returned 500. Added an active-QR lookup; a gym without a QR now returns the expected 404.
3. `seed.py --reset` failed when test logins had created `sessions` rows referencing seed users. Reset now deletes sessions only for seed-domain users before deleting those users. Seed exceptions now exit nonzero instead of appearing successful.

## Frontend coverage and gaps

Implemented today: home/marketing page, gym list with text/equipment/facility filters and pagination, gym details (equipment, facilities, hours, rating summary and contacts), favorite toggle, pricing-plan listing, login/signup/email verification, a generic account dashboard, and an OpenAPI-driven feature explorer. Basic loading, empty/error messages and toast feedback exist.

Missing versus the product goal: map and geolocation; gym photo gallery and review list; subscription checkout/payment UI; QR/face check-in and member attendance history; editable member profile and notifications; member-to-gym/dietician chat; role-specific member/owner/admin dashboards; owner registration/editing, photo upload, plans, announcements, staff, QR and payout management; admin verification/payment/reconciliation workflows; and a member-facing workout-plan/session/progress UI. There is no light-theme toggle. The generic API explorer is not a substitute for these interfaces.

## Endpoint inventory and smoke results

Paths below are the currently published OpenAPI operations. GET entries show their observed status using a seeded role account and safe fixture IDs; 403/404 are expected for role-restricted or absent resources. State-changing operations are listed but not executed against the configured remote database. The pure workout-planner POST operations were exercised. `/ws/chat` is documented separately because its OpenAPI entry is synthetic.

### Admin | Audit Logs

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/admin/audit-logs/` | HTTP 200 |
| DELETE | `/api/v1/admin/audit-logs/purge` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/admin/audit-logs/{audit_log_id}` | HTTP 404 |

### Admin | Dieticians

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/admin/dieticians/` | HTTP 200 |
| GET | `/api/v1/admin/dieticians/{dietician_id}` | HTTP 404 |
| POST | `/api/v1/admin/dieticians/{dietician_id}/activate` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/dieticians/{dietician_id}/suspend` | Not invoked: mutation or external side effect risk |

### Admin | Gyms

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/admin/gyms/` | HTTP 200 |
| GET | `/api/v1/admin/gyms/{gym_id}` | HTTP 200 |
| POST | `/api/v1/admin/gyms/{gym_id}/activate` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/gyms/{gym_id}/close` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/gyms/{gym_id}/suspend` | Not invoked: mutation or external side effect risk |

### Admin | Invites

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/admin/admin-invites/` | HTTP 403 |
| POST | `/api/v1/admin/admin-invites/` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/admin-invites/{invite_id}/resend` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/admin-invites/{invite_id}/revoke` | Not invoked: mutation or external side effect risk |

### Admin | Payments

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/admin/payments/` | HTTP 200 |
| GET | `/api/v1/admin/payments/{payment_id}` | HTTP 404 |

### Admin | Payouts

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/admin/payouts/` | HTTP 200 |
| POST | `/api/v1/admin/payouts/` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/admin/payouts/gyms/{gym_id}/payout-destination` | HTTP 200 |
| POST | `/api/v1/admin/payouts/gyms/{gym_id}/payout-destination/disable` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/payouts/gyms/{gym_id}/payout-destination/enable` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/payouts/gyms/{gym_id}/payout-destination/verify` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/payouts/webhook` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/admin/payouts/{payout_id}` | HTTP 404 |
| POST | `/api/v1/admin/payouts/{payout_id}/approve` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/payouts/{payout_id}/cancel` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/admin/payouts/{payout_id}/events` | HTTP 404 |
| POST | `/api/v1/admin/payouts/{payout_id}/process` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/payouts/{payout_id}/refresh` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/payouts/{payout_id}/retry` | Not invoked: mutation or external side effect risk |

### Admin | Platform Announcements

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/admin/platform/announcements/` | HTTP 200 |
| POST | `/api/v1/admin/platform/announcements/` | Not invoked: mutation or external side effect risk |
| PATCH | `/api/v1/admin/platform/announcements/{announcement_id}` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/platform/announcements/{announcement_id}/archive` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/platform/announcements/{announcement_id}/publish` | Not invoked: mutation or external side effect risk |

### Admin | Platform Notifications

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/admin/platform/notifications/` | HTTP 200 |
| POST | `/api/v1/admin/platform/notifications/broadcast` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/platform/notifications/users/{user_id}` | Not invoked: mutation or external side effect risk |

### Admin | Reconciliation

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/admin/payments/reconciliation-events/` | HTTP 200 |
| GET | `/api/v1/admin/payments/reconciliation-events/{reconciliation_event_id}` | HTTP 404 |
| PATCH | `/api/v1/admin/payments/reconciliation-events/{reconciliation_event_id}` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/payments/reconciliation-events/{reconciliation_event_id}/verify` | Not invoked: mutation or external side effect risk |

### Admin | Subscriptions

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/admin/subscriptions/` | HTTP 200 |
| GET | `/api/v1/admin/subscriptions/{subscription_id}` | HTTP 404 |
| POST | `/api/v1/admin/subscriptions/{subscription_id}/cancel` | Not invoked: mutation or external side effect risk |

### Admin | Users

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/admin/users/` | HTTP 200 |
| GET | `/api/v1/admin/users/{user_id}` | HTTP 200 |
| POST | `/api/v1/admin/users/{user_id}/activate` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/admin/users/{user_id}/checkins` | HTTP 200 |
| POST | `/api/v1/admin/users/{user_id}/demote-admin` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/users/{user_id}/limit` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/users/{user_id}/promote-to-admin` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/users/{user_id}/promote-to-superadmin` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/admin/users/{user_id}/sessions` | HTTP 200 |
| POST | `/api/v1/admin/users/{user_id}/sessions/{session_id}/revoke` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/users/{user_id}/suspend` | Not invoked: mutation or external side effect risk |

### Admin | Verifications

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/admin/verifications/` | HTTP 200 |
| GET | `/api/v1/admin/verifications/{application_id}` | HTTP 200 |
| POST | `/api/v1/admin/verifications/{application_id}/add-note` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/verifications/{application_id}/approve` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/verifications/{application_id}/clear-more-info` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/verifications/{application_id}/reject` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/admin/verifications/{application_id}/request-more-info` | Not invoked: mutation or external side effect risk |

### Auth

| Method | Path | Phase 1 check |
|---|---|---|
| POST | `/api/v1/auth/admin-invites/{token}/accept` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/auth/logout` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/auth/me` | HTTP 200 |
| POST | `/api/v1/auth/refresh` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/auth/resend-verification` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/auth/signin` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/auth/signup` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/auth/verify-email` | Not invoked: mutation or external side effect risk |

### Dieticians

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/dieticians/` | HTTP 200 |
| PATCH | `/api/v1/dieticians/client-assignments/{assignment_id}` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/dieticians/me/assignments` | HTTP 403 |
| GET | `/api/v1/dieticians/me/dieticians` | HTTP 200 |
| GET | `/api/v1/dieticians/me/verification` | HTTP 403 |
| POST | `/api/v1/dieticians/me/verification/{application_id}/withdraw` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/dieticians/request-verification` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/dieticians/{dietician_id}` | HTTP 404 |
| POST | `/api/v1/dieticians/{dietician_id}/assignments` | Not invoked: mutation or external side effect risk |

### Gyms

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/gyms/` | HTTP 200 |
| POST | `/api/v1/gyms/` | Not invoked: mutation or external side effect risk |
| DELETE | `/api/v1/gyms/documents/{gym_document_id}` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/gyms/me/verification` | HTTP 200 |
| POST | `/api/v1/gyms/me/verification/{application_id}/withdraw` | Not invoked: mutation or external side effect risk |
| DELETE | `/api/v1/gyms/photos/{gym_photo_id}` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/gyms/request-verification` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/gyms/search` | HTTP 200 |
| DELETE | `/api/v1/gyms/{gym_id}` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/gyms/{gym_id}` | HTTP 200 |
| PATCH | `/api/v1/gyms/{gym_id}` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/gyms/{gym_id}/announcements` | HTTP 200 |
| POST | `/api/v1/gyms/{gym_id}/announcements` | Not invoked: mutation or external side effect risk |
| PATCH | `/api/v1/gyms/{gym_id}/announcements/{announcement_id}` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/gyms/{gym_id}/announcements/{announcement_id}/publish` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/gyms/{gym_id}/checkin` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/gyms/{gym_id}/checkins` | HTTP 200 |
| GET | `/api/v1/gyms/{gym_id}/documents` | HTTP 200 |
| POST | `/api/v1/gyms/{gym_id}/documents` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/gyms/{gym_id}/favorite` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/gyms/{gym_id}/photos` | HTTP 200 |
| POST | `/api/v1/gyms/{gym_id}/photos` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/gyms/{gym_id}/qr` | HTTP 404 |
| POST | `/api/v1/gyms/{gym_id}/qr` | Not invoked: mutation or external side effect risk |
| DELETE | `/api/v1/gyms/{gym_id}/receive-payments` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/gyms/{gym_id}/receive-payments` | HTTP 200 |
| PATCH | `/api/v1/gyms/{gym_id}/receive-payments` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/gyms/{gym_id}/receive-payments` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/gyms/{gym_id}/staff` | HTTP 200 |
| POST | `/api/v1/gyms/{gym_id}/staff` | Not invoked: mutation or external side effect risk |
| DELETE | `/api/v1/gyms/{gym_id}/staff/{staff_id}` | Not invoked: mutation or external side effect risk |

### Health

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/health/` | HTTP 200 |

### Member Area

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/member/checkins` | HTTP 200 |
| GET | `/api/v1/member/subscription` | HTTP 200 |
| GET | `/api/v1/member/summary` | HTTP 200 |
| GET | `/api/v1/member/updates` | HTTP 200 |

### Messaging

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/messages/conversations` | HTTP 200 |
| GET | `/api/v1/messages/conversations/{user_id}` | HTTP 200 |
| POST | `/api/v1/messages/send` | Not invoked: mutation or external side effect risk |
| DELETE | `/api/v1/messages/{message_id}` | Not invoked: mutation or external side effect risk |

### Notifications

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/notifications/inbox` | HTTP 200 |
| POST | `/api/v1/notifications/inbox/read-all` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/notifications/inbox/{notification_id}/read` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/notifications/register` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/notifications/test-notification` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/notifications/tokens` | HTTP 200 |
| DELETE | `/api/v1/notifications/unregister` | Not invoked: mutation or external side effect risk |
| DELETE | `/api/v1/notifications/unregister-all` | Not invoked: mutation or external side effect risk |

### Owner Dashboard

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/owner/gyms` | HTTP 200 |
| GET | `/api/v1/owner/gyms/{gym_id}/announcements` | HTTP 200 |
| POST | `/api/v1/owner/gyms/{gym_id}/announcements/{announcement_id}/archive` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/owner/gyms/{gym_id}/overview` | HTTP 200 |
| GET | `/api/v1/owner/gyms/{gym_id}/recent-checkins` | HTTP 200 |
| GET | `/api/v1/owner/verification` | HTTP 200 |

### Payments

| Method | Path | Phase 1 check |
|---|---|---|
| POST | `/api/v1/payments/initialize` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/payments/verify/{reference}` | Not invoked: mutation or external side effect risk |
| POST | `/api/v1/payments/webhook` | Not invoked: mutation or external side effect risk |

### Paystack

| Method | Path | Phase 1 check |
|---|---|---|
| POST | `/api/v1/paystack/webhook` | Not invoked: mutation or external side effect risk |

### Subscription Plans

| Method | Path | Phase 1 check |
|---|---|---|
| GET | `/api/v1/subscription-plans/` | HTTP 200 |
| POST | `/api/v1/subscription-plans/` | Not invoked: mutation or external side effect risk |
| DELETE | `/api/v1/subscription-plans/{tier_id}` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/subscription-plans/{tier_id}` | HTTP 200 |
| PUT | `/api/v1/subscription-plans/{tier_id}` | Not invoked: mutation or external side effect risk |

### Users

| Method | Path | Phase 1 check |
|---|---|---|
| POST | `/api/v1/users/announcements/{announcement_id}/read` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/users/face` | HTTP 200 |
| POST | `/api/v1/users/face` | Not invoked: mutation or external side effect risk |
| GET | `/api/v1/users/{user_id}/checkins` | HTTP 200 |
| GET | `/api/v1/users/{user_id}/favorites` | HTTP 200 |

### WebSocket

| Method | Path | Phase 1 check |
|---|---|---|
| WS | `/ws/chat` | Documented; live handshake not attempted |

### Workout Planner

| Method | Path | Phase 1 check |
|---|---|---|
| POST | `/api/v1/planner/generate` | HTTP 200; 4-week plan |
| POST | `/api/v1/planner/next-load` | HTTP 200; progression response |
| GET | `/api/v1/planner/options` | HTTP 200 |

## Non-OpenAPI app routes

- `GET /` redirects to `/site/`.
- `GET /site/` and static files are served from `frontend/`; `/site/` returned HTTP 200 during the audit.
- `GET /docs` and `GET /openapi.json` are served by FastAPI; `/docs` returned HTTP 200.

## Phase 1 changed files

- `app/main.py` ? mount existing member, owner and workout-planner routers.
- `app/crud/gym_qr_code.py` ? add active QR lookup used by the existing gym QR GET route.
- `seed.py` ? clean up seeded test sessions during reset and return nonzero on actual failures.
- `seed_log.txt` ? refreshed output from the successful reset/reseed.
- `PHASE1_AUDIT.md` ? this endpoint inventory, test record and frontend gap report.

Phase 1 is complete. No Phase 2 design-system work was started.
