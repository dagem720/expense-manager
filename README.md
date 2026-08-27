# Expense Manager

A multi-user expense tracking platform: **Next.js (App Router)** frontend, **Django REST Framework** backend, **PostgreSQL** database. Every user can create, edit, search, filter, and get a dashboard summary of their own expenses — and only their own.

## Quick start

```bash
cp .env.example .env        # fill in real secrets for anything beyond local dev
docker compose up --build
```

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000/api
- Django admin: http://localhost:8000/admin (create a superuser first: `docker compose exec backend python manage.py createsuperuser`)

Migrations and seed data (default expense categories) run automatically on backend startup.

## Architecture

**Monorepo, not microservices.** This is one bounded domain (expenses) owned by one team, so `backend/` and `frontend/` live in one repo and deploy as two services. Splitting further into microservices would add network hops, distributed-transaction complexity, and operational overhead with no corresponding benefit at this scale — that tradeoff only pays off once you have genuinely independent teams or wildly different scaling needs per subdomain.

```
Expense Manager/
├── docker-compose.yml       # Postgres + Django + Next.js, one command to run everything
├── backend/                 # Django REST Framework API
│   ├── config/               # settings, urls, wsgi/asgi
│   ├── accounts/               # custom User model, auth endpoints
│   ├── expenses/                 # Category, Expense models + API
│   └── core/                       # shared: request-id middleware, envelope responses,
│                                       exception handling, pagination, auth, cookies
└── frontend/                # Next.js App Router
    ├── app/                   # (auth) and (dashboard) route groups
    ├── lib/                     # API client, zod schemas, formatting
    ├── components/                # forms, table, charts
    └── middleware.ts                # fast non-authoritative route gate
```

The browser never talks to Django directly. `next.config.js` proxies `/api/*` to the Django backend, so from the browser's point of view the API is same-origin — auth cookies are first-party with no CORS or third-party-cookie handling needed on the client.

## Authentication & authorization

**Authentication** (are you who you say you are) and **authorization** (are you allowed to touch *this* row) are handled by two separate, independent mechanisms:

- **Authentication** — JWT access/refresh tokens (`djangorestframework-simplejwt`), issued on login/register and stored as `httpOnly`, `Secure`, `SameSite=Lax` cookies (never in `localStorage`, never readable by JS). `core/authentication.py` reads the token from the cookie, or falls back to a standard `Authorization: Bearer <token>` header — so the same API works for the browser *and* for `curl`/Postman/any non-browser client. The access token expires in 15 minutes; the frontend's API client (`lib/api.ts`) transparently retries once through `POST /api/auth/refresh` on a 401 before giving up.
- **Authorization** — every list/detail endpoint scopes its queryset to `request.user` (`core/viewsets.py: UserScopedModelViewSet`). A request for another user's expense isn't rejected with 403 — it's **404**, because it's simply absent from that user's queryset. This avoids leaking whether a given ID even exists to someone who doesn't own it. This is enforced server-side on every request; there is no client-side check anywhere that data access relies on.

**CSRF.** DRF exempts its views from Django's normal CSRF middleware, so cookie-based JWT auth needed its own protection reproducing what `SessionAuthentication` does: `core/authentication.py` runs the same double-submit-cookie check for any state-changing request authenticated via cookie (not needed for `Authorization: Bearer` clients, which carry no ambient browser-attached credential). The frontend reads the non-httpOnly `csrftoken` cookie and sends it back as `X-CSRFToken` on every mutating request.

**Change password** invalidates every outstanding session for that user (not just the current one) by blacklisting all of their refresh tokens — a genuine multi-table write (`User` + every `OutstandingToken` row) wrapped in `transaction.atomic()` so it can't partially fail.

**Email verification (OTP).** Registration creates the user with `is_active=False` and emails a 6-digit code (`accounts/otp.py`); `User.is_active` doubles as "email verified" so SimpleJWT itself refuses to authenticate an unverified account — enforced everywhere, not just at login. `POST /api/auth/verify-email` activates the account and logs the user in; `POST /api/auth/resend-otp` issues a fresh code. Logging in before verifying returns **403 `email_not_verified`** (distinct from a plain wrong-password 401) so the frontend can offer a "verify now" link instead of a dead-end error.

**Forgot / reset password** uses the same OTP mechanism (`POST /api/auth/forgot-password` → `POST /api/auth/reset-password`), and — like change-password — invalidates every existing session on success. Both endpoints return the same response whether or not the email exists, so neither can be used to enumerate accounts.

**Password policy**: 8+ characters, at least one uppercase letter, one lowercase letter, one number, and one symbol (`accounts/validators.py: StrongPasswordValidator`, alongside Django's built-in length/common-password checks) — enforced everywhere a password is set: register, change-password, reset-password.

## API design

Every response — success or error — uses one consistent envelope, applied uniformly via `core/views.py: EnvelopeMixin` rather than being hand-built per view:

```json
{ "success": true,  "data": { "...": "..." }, "error": null, "meta": { "request_id": "..." } }
{ "success": false, "data": null, "error": { "code": "validation_error", "message": "...", "details": { "amount": ["Amount must be greater than zero."] } }, "meta": { "request_id": "..." } }
```

Status codes are used as intended: `201` create, `204` delete (genuinely empty body — see note below), `400` validation, `401` unauthenticated, `404` not-found-or-not-yours, `429` throttled.

`POST /api/auth/login` and `/register` are rate-limited (`10/min` per IP) to blunt credential stuffing.

## Request tracing across the stack

Every request gets an `X-Request-ID` — generated once in the browser's `lib/api.ts` fetch wrapper, forwarded through the Next.js proxy, and read (or generated, if absent) by `core/middleware.py: RequestIDMiddleware` on the Django side. It's bound to a `contextvar` for the lifetime of the request, so every structured JSON log line Django emits while handling that request — from any middleware, view, or the exception handler — carries the same id. One user action that triggers multiple backend calls (e.g. loading the dashboard) stays correlated end-to-end: `grep request_id=<id>` across the logs reconstructs the whole chain, without needing a separate tracing backend at this scale.

## Query performance

- A composite index on `(user, date)` on `Expense` — the column pair every dashboard and filtered-list query keys off.
- The dashboard is a **fixed handful of `aggregate()`/`annotate()` queries** (totals, monthly breakdown via `TruncMonth`, per-category sums) — never a Python-side loop over raw rows.
- `select_related('category')` on the expense list/detail views to avoid N+1 queries.
- List endpoints are paginated (`LimitOffsetPagination`, capped at 100) — no endpoint can return an unbounded result set.
- Search/filter/sort go through `django-filter` and DRF's `SearchFilter`/`OrderingFilter` with explicit field allow-lists, so a client can't sort by an arbitrary column — including sorting by category name (`core/filters.py: AliasingOrderingFilter` maps the client-facing `ordering=category` to the real `category__name` lookup).
- Bulk delete (`POST /api/expenses/bulk-delete`) runs as one `queryset.filter(id__in=...).delete()` against the caller's own already-scoped queryset — one query, and it's structurally impossible to delete another user's row no matter what ids are sent.

## Multi-currency

Each expense carries its own currency (`Expense.currency`, one of 15 common ISO codes) — shown with its own symbol everywhere in the expense list. Every dashboard stat card reflects every currency the user actually has: "Total expenses", "This month", and "This week" list each currency's own honest total side by side (e.g. "$30.00 £15.00 €5.00", never blended into one "$20"-style number); "Top category" and "Biggest expense" break out per currency the same way; "Most frequent category" is a pure count with no amount involved, so it's currency-agnostic by nature and spans every currency in one answer. The one place that still resolves to a single "reporting currency" (`settings.BASE_CURRENCY` by default, or whichever currency is currently selected) is the "Spending by category" pie chart — a pie's slice proportions are only meaningful in one unit — switchable with one click on the "Spending by currency" chart next to it.

## Interactive dashboard

Every chart is clickable and filters the whole dashboard at once — click a category or currency pie slice, or a bar in the trend chart, and `GET /api/dashboard` re-requests with `category`/`currency`/`date_from`/`date_to` query params (`DashboardQuerySerializer`) that narrow every stat card, both pie charts, and the trend chart together. Click the same segment again (or "Clear all filters") to reset.

The trend chart supports daily/weekly/monthly granularity via a segmented control. Daily is intentionally sparse — only days with an actual expense get a bar, over a rolling 30-day window. Weekly and monthly are zero-filled instead — every week/month in the window gets a bucket even at $0, so the chart always reads as a complete, gapless timeline: weekly shows one month (this month by default, or whichever month is in focus via a date filter) broken into its weeks, and monthly shows the last 6 months. Clicking a bar sets an exact `date_from`/`date_to` for the rest of the dashboard, using each bucket's correctly-computed end date (day/week/month-end).

## Security

- CORS: explicit origin allow-list from `CORS_ALLOWED_ORIGINS`, never a wildcard.
- Passwords: Django's built-in validators (length, common-password, similarity-to-user-attrs checks) on register and change-password.
- Secrets: environment variables only (`.env`, gitignored); `.env.example` documents every variable with no real values.
- SQL injection: not applicable — all queries go through the Django ORM's parameterized queries.
- OTP codes are hashed at rest (`django.contrib.auth.hashers.make_password`) — never stored in plaintext — and every OTP/reset endpoint is rate-limited (`5/min` per IP).
- Email: defaults to Django's console backend (prints to the backend log — zero setup for local dev); point `DJANGO_EMAIL_BACKEND` at SMTP via env vars for real delivery, no code change needed.

## Running tests

```bash
docker compose exec backend python -m pytest
```

52 tests cover: registration/login/logout/refresh/change-password cookie flows, the full register → OTP → verify-email → login loop (including wrong/expired/reused codes and resend), forgot/reset-password (including the non-consuming code pre-check) and its deliberate "no account found" UX, strong-password rejection, that a user genuinely cannot list/read/update/delete another user's expenses (404, not just a UI hide) — including bulk-delete silently ignoring ids that aren't theirs, required-field and business-rule validation (positive amount, non-future date, valid currency), dashboard aggregate correctness against hand-computed totals (base-currency scoping, the currency/category/date-range query-param filters, the by-currency breakdown, and daily/weekly/monthly trend windows with correct period-end math), search/filter/sort (including the category-name alias and that an unrecognized field is ignored rather than erroring), and the CSRF protection itself (a forged cookie-only write is rejected; a `Bearer`-header write is not subject to CSRF; a correctly-tokened cookie write succeeds).

## Known limitations / follow-ups

- **Frontend dependency freshness.** `next@14.2.35` is the latest patch on the 14.x line (fixes the critical CVE present in earlier 14.2.x); `npm audit` still flags some advisories whose ranges nominally extend into 14.x. A full Next 15/16 + React 19 migration is a reasonable next step but wasn't done here to avoid shipping an under-tested major-version jump.
- **Local dev without Docker.** If you don't have Docker, the backend can run against SQLite for quick iteration, but `psycopg2-binary` (and therefore the real Postgres path) requires a supported Python (3.9–3.13; not yet 3.14) — use Docker Compose, which pins Python 3.12, for anything beyond a quick check.
- **Dockerfile is dev-oriented** (`runserver`, `next dev`, with hot reload). For a real deployment, swap the backend `CMD` for `gunicorn` (documented inline in `backend/Dockerfile`) and run `next build && next start` for the frontend.
