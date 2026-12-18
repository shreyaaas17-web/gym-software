# IMPULSO progress tracker

Updated: 2026-12-17
Status: [x] done, [~] in progress, [ ] not started

| # | Phase | Status | Remaining |
|---|-------|--------|-----------|
| 1 | Audit | [x] | Write routes still untested (see PHASE1_AUDIT.md) |
| 2 | Design system | [~] | Browser test; shared components (tabs, table, form errors); states on other pages; mobile pass |
| 3 | Member interface | [~] | Gym photos/reviews, subscribe/pay, check-in, history, profile, notifications, chat |
| 4 | Owner interface | [ ] | Dashboard, gym editor, photos, plans, announcements, staff, QR, payouts, verification |
| 5 | Admin interface | [ ] | Stats, approvals, users/gyms, payments, audit logs, announcements |
| 6 | Fitness module | [ ] | Plans, session logging, charts |
| 7 | Payments | [ ] | Provider abstraction, Razorpay test mode, mock mode |
| 8 | Quality | [ ] | Validation, pagination, rate limits, indexes, pytest |
| 9 | Deployment | [ ] | Dockerfile, /health, env CORS, .gitignore, README |

## Done in Phase 2 so far (not yet run in a browser)
- ui.css: light theme, keyboard focus rings, skeleton styles
- ui.js: theme toggle (saved per browser), skeleton helper
- Gym list: skeleton loading, "Clear filters" on empty, "Try again" on error

## Done in Phase 3 so far (not yet run in a browser)
- maps.js: #/map page (Leaflet + OpenStreetMap), "Near me", radius filter, distance list, directions
- app/crud/gym.py: guard against an acos rounding error in the radius search

## Known issues
- Gym search ignores the equipment and facility filters when a search term is entered (Phase 3)
- Plan prices show no currency symbol (Phase 7)
- frontend/fx.js is not loaded by index.html; decide whether to use or remove it
- CORS origins are hard-coded in app/main.py (Phase 9)
