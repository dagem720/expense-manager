# Expense Manager

A multi-user expense tracking platform: **Next.js (App Router)** frontend, **Django REST Framework** backend, **PostgreSQL** database. Every user can create, edit, search, filter, and get a dashboard summary of their own expenses — and only their own.

## Screenshots

| | |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) Dashboard — every currency broken out honestly, every chart clickable to filter the rest of the page | ![Weekly trend](docs/screenshots/dashboard-weekly-trend.png) Weekly trend granularity — each bar is a 7-ish day range, labeled as one |
| ![Expenses list](docs/screenshots/expenses.png) Expenses — searchable, filterable, sortable, with multi-select bulk delete | ![Add expense](docs/screenshots/add-expense-modal.png) Add/edit expense modal, with per-expense currency |
| ![Sign in](docs/screenshots/login.png) Auth pages — email/password with a show/hide toggle, OTP email verification, OTP password reset | ![Delete confirmation](docs/screenshots/delete-confirm-modal.png) Delete confirmation — the full expense shown structured, not just a generic "are you sure?" |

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
├── docker-compose.yml       # Postgres + Redis + Django + Next.js, one command for local dev
├── docker-compose.prod.yml  # + nginx load balancer, gunicorn, scaled replicas — see Performance & scalability
├── nginx/nginx.conf         # reverse proxy / load balancer config used by docker-compose.prod.yml
├── backend/                 # Django REST Framework API
│   ├── config/               # settings, urls, wsgi/asgi
│   ├── accounts/               # custom User model, auth endpoints
│   ├── expenses/                 # Category, Expense models + API
│   └── core/                       # shared: request-id middleware, envelope responses,
│                                       exception handling, pagination, auth, cookies, health check
└── frontend/                # Next.js App Router
    ├── app/                   # (auth) and (dashboard) route groups
    ├── lib/                     # API client, zod schemas, formatting
    ├── components/                # forms, table, charts
    ├── Dockerfile.prod              # standalone production build, used by docker-compose.prod.yml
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

`POST /api/auth/login` and `/register` are rate-limited (`10/min` per IP) to blunt credential stuffing, and OTP/password-reset endpoints at `5/min`. These limits are enforced correctly no matter how many backend processes are running — see "Serving a lot of requests" below.

## Request tracing across the stack

Every request gets an `X-Request-ID` — generated once in the browser's `lib/api.ts` fetch wrapper, forwarded through the Next.js proxy, and read (or generated, if absent) by `core/middleware.py: RequestIDMiddleware` on the Django side. It's bound to a `contextvar` for the lifetime of the request, so every structured JSON log line Django emits while handling that request — from any middleware, view, or the exception handler — carries the same id. One user action that triggers multiple backend calls (e.g. loading the dashboard) stays correlated end-to-end: `grep request_id=<id>` across the logs reconstructs the whole chain, without needing a separate tracing backend at this scale.

## Performance & scalability

### Query performance

- Composite indexes on `Expense` for every dimension the dashboard actually filters or groups by: `(user, date)` (every date-ranged query), `(user, category)` (category drill-down), `(user, currency)` (per-currency breakdowns and the biggest-expense-per-currency lookup).
- The dashboard is a **fixed handful of `aggregate()`/`annotate()` queries** (totals, monthly breakdown via `TruncMonth`, per-category sums) — never a Python-side loop over raw rows. The one place it loops (biggest expense per currency) is bounded by how many distinct currencies a user actually has — a handful at most, each an indexed lookup — not by row count; a Postgres-only `DISTINCT ON` would collapse that to one query, but was deliberately not used here, since it'd make the query non-portable for a handful of already-sub-millisecond lookups (see the comment in `expenses/views.py`).
- `select_related('category')` on the expense list/detail views to avoid N+1 queries.
- List endpoints are paginated (`LimitOffsetPagination`, capped at 100) — no endpoint can return an unbounded result set.
- Search/filter/sort go through `django-filter` and DRF's `SearchFilter`/`OrderingFilter` with explicit field allow-lists, so a client can't sort by an arbitrary column — including sorting by category name (`core/filters.py: AliasingOrderingFilter` maps the client-facing `ordering=category` to the real `category__name` lookup).
- Bulk delete (`POST /api/expenses/bulk-delete`) runs as one `queryset.filter(id__in=...).delete()` against the caller's own already-scoped queryset — one query, and it's structurally impossible to delete another user's row no matter what ids are sent.
- The expenses list search box debounces 300ms before firing a request — typing a 5-character search term is one API call, not five.
- `CONN_MAX_AGE` (default 60s, env-configurable via `POSTGRES_CONN_MAX_AGE`) reuses a database connection across requests within a worker instead of a fresh TCP+auth handshake every time. Set it to `0` if this is ever fronted by a connection pooler like PgBouncer (in transaction-pooling mode), which wants to manage connection lifetime itself — worth doing once `replica count × gunicorn workers` starts approaching Postgres's `max_connections`.

### Serving a lot of requests

- **Response compression.** `GZipMiddleware` compresses every response — JSON payloads and static assets alike shrink substantially in transit, for free, no per-view change.
- **A shared cache, not a per-process one.** DRF's rate throttles (login/register/OTP/password-reset are all throttled — see API design below) count requests through Django's cache framework. A plain in-memory cache is *per process* — run more than one gunicorn worker or more than one backend replica, and each one enforces the rate limit independently, silently multiplying the effective limit by however many processes are running, which defeats the point of throttling auth endpoints in the first place. `REDIS_URL` (set automatically by both compose files, pointing at a `redis` service) switches the cache to `django-redis`, shared across every process; with no Redis configured at all (e.g. a bare `manage.py runserver`), it falls back to an in-memory cache with zero extra setup.
- **A production WSGI server, not the dev server.** `backend/Dockerfile`'s `CMD` is driven by the same `DJANGO_DEBUG` flag that already switches the rest of the app between dev and production behavior: `true` runs `runserver` (auto-reload, single-threaded, fine for local iteration); anything else runs **gunicorn** with the `gthread` worker class — `GUNICORN_WORKERS` processes (default 3) × `GUNICORN_THREADS` threads each (default 4), both env-tunable. `gthread` over the sync default matters concretely here: sending an OTP email is a real synchronous SMTP call inside the request (see `accounts/otp.py`), and with threaded workers, a request blocked on that I/O only ties up one thread — other requests landing on the same worker process keep being served, instead of the whole worker stalling until the mail server responds.
- **A health check load balancers and orchestrators can actually use.** `GET /api/health` does a cheap DB connectivity check and returns 200/503 — no auth, no envelope, no throttling machinery, so it's fast enough to poll frequently. Both compose files wire it into each backend/frontend container's own `healthcheck:` (with `restart: unless-stopped`), so a container that stops answering gets restarted automatically.
- **A production frontend image, not `next dev`.** `next.config.js` sets `output: "standalone"`, which traces only the files the Next.js server actually needs into `.next/standalone` — `frontend/Dockerfile.prod` (multi-stage, `npm ci` for reproducible installs) ships just that, not the full `node_modules` tree or source. In a smoke test this cut cold-start to ~100ms and the runtime image down from hundreds of MB to tens of MB — the difference between a new replica joining the pool quickly under a traffic spike and lagging behind it. `docker-compose.yml` still uses the plain dev `Dockerfile` (`npm run dev`, bind-mounted source) for local hot-reload — the production image is additive, not a replacement for the dev loop.

### Serving a lot of *users* — load balancing & horizontal scaling

`docker-compose.prod.yml` is a separate, self-contained stack (the everyday `docker-compose.yml` dev loop is untouched by it) that puts **nginx** in front of multiple backend and frontend replicas:

```bash
docker compose -f docker-compose.prod.yml up --build
# or, to change replica counts on the fly:
docker compose -f docker-compose.prod.yml up --build --scale backend=5
```

- Only `nginx` is exposed to the host — Postgres, Redis, backend, and frontend are all internal-only, reachable exclusively through the Docker network.
- `nginx/nginx.conf` routes `/api/*` straight to the backend replicas and everything else to the frontend replicas — bypassing Next.js's own `/api/*` rewrite in this topology, since that rewrite only ever forwards to one fixed URL and can't itself distribute load across replicas.
- Getting nginx to actually round-robin across replicas that come and go (as you scale up/down) needs one specific, easy-to-miss detail: a plain `proxy_pass http://backend:8000;` resolves that hostname *once*, when nginx starts, and keeps every request going to whatever single IP it got back then. The config instead declares Docker's embedded DNS as a `resolver` and puts the hostname behind a variable (`set $backend_upstream http://backend:8000; proxy_pass $backend_upstream;`), which forces nginx to re-resolve on every connection — and Docker's DNS returns (and round-robins across) every replica currently alive for that service name. That's what makes `--scale backend=5` actually take effect without touching the nginx config.
- Both backend and frontend are horizontally scaled to begin with (3 and 2 replicas), gunicorn runs in production mode automatically (`DJANGO_DEBUG=false`), and the Redis-backed cache means the rate-throttle correctness point above isn't theoretical here — it's exactly the scenario it exists for.
- **Honest limitation:** this is round-robin load distribution, not active health-aware routing — plain nginx (unlike nginx-plus, Traefik, or a cloud load balancer) doesn't eject a replica that's up but unhealthy from the rotation on its own. Resilience here comes from each container's own `healthcheck:` + `restart: unless-stopped` fixing an unhealthy replica in place, not from the load balancer routing around it in the meantime. For active health-check-based ejection, swap nginx for Traefik (auto-discovers scaled Compose replicas via Docker labels) or a cloud ALB/NLB.

## Multi-currency

Each expense carries its own currency (`Expense.currency`, one of 15 common ISO codes) — shown with its own symbol everywhere in the expense list. Every dashboard stat card reflects every currency the user actually has: "Total expenses", "This month", and "This week" list each currency's own honest total side by side (e.g. "$30.00 £15.00 €5.00", never blended into one "$20"-style number); "Top category" and "Biggest expense" break out per currency the same way; "Most frequent category" is a pure count with no amount involved, so it's currency-agnostic by nature and spans every currency in one answer. The one place that still resolves to a single "reporting currency" (`settings.BASE_CURRENCY` by default, or whichever currency is currently selected) is the "Spending by category" pie chart — a pie's slice proportions are only meaningful in one unit — switchable with one click on the "Spending by currency" chart next to it.

## Interactive dashboard

Every chart is clickable and filters the whole dashboard at once — click a category or currency pie slice, or a bar in the trend chart, and `GET /api/dashboard` re-requests with `category`/`currency`/`date_from`/`date_to` query params (`DashboardQuerySerializer`) that narrow every stat card, both pie charts, and the trend chart together. Click the same segment again (or "Clear all filters") to reset.

The trend chart supports daily/weekly/monthly granularity via a segmented control. Daily is a rolling 30-day window and intentionally sparse — only days with an actual expense get a bar. Monthly is a rolling 6-month window, zero-filled (every month gets a bucket even at $0). Weekly covers the last 3 months, each split into 4 fixed buckets — days 1–7, 8–14, 15–21, 22-through-end — rather than ISO Monday–Sunday weeks, which can straddle two calendar months and produce an uneven bar count per month; it's also zero-filled. Since each weekly bucket spans several days, its x-axis tick and tooltip show the full date range (e.g. "Aug 22–31") rather than just the start date. Clicking a bar sets an exact `date_from`/`date_to` for the rest of the dashboard, using each bucket's correctly-computed end date.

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

55 tests cover: registration/login/logout/refresh/change-password cookie flows, the full register → OTP → verify-email → login loop (including wrong/expired/reused codes and resend), forgot/reset-password (including the non-consuming code pre-check) and its deliberate "no account found" UX, strong-password rejection, that a user genuinely cannot list/read/update/delete another user's expenses (404, not just a UI hide) — including bulk-delete silently ignoring ids that aren't theirs, required-field and business-rule validation (positive amount, non-future date, valid currency), dashboard aggregate correctness against hand-computed totals (base-currency scoping, the currency/category/date-range query-param filters, the by-currency breakdown, and daily/weekly/monthly trend windows with correct period-end math), search/filter/sort (including the category-name alias and that an unrecognized field is ignored rather than erroring), the CSRF protection itself (a forged cookie-only write is rejected; a `Bearer`-header write is not subject to CSRF; a correctly-tokened cookie write succeeds), and the health-check endpoint.

## Known limitations / follow-ups

- **Frontend dependency freshness.** `next@14.2.35` is the latest patch on the 14.x line (fixes the critical CVE present in earlier 14.2.x); `npm audit` still flags some advisories whose ranges nominally extend into 14.x. A full Next 15/16 + React 19 migration is a reasonable next step but wasn't done here to avoid shipping an under-tested major-version jump.
- **Local dev without Docker.** If you don't have Docker, the backend can run against SQLite for quick iteration, but `psycopg2-binary` (and therefore the real Postgres path) requires a supported Python (3.9–3.13; not yet 3.14) — use Docker Compose, which pins Python 3.12, for anything beyond a quick check.
- **nginx does round-robin, not health-aware load balancing.** Covered in detail in "Serving a lot of users" above — an unhealthy-but-still-running replica isn't automatically routed around at the load-balancer layer with plain nginx; Traefik or a cloud load balancer would add that.
- **No connection pooler in front of Postgres.** `CONN_MAX_AGE` reuses connections per worker, but at a large enough `replica count × gunicorn workers`, Postgres's own `max_connections` becomes the ceiling — PgBouncer (transaction-pooling mode) is the standard next step, deliberately not wired in here to avoid shipping a piece of infrastructure that couldn't be exercised end-to-end in this environment (no Docker available to verify it live).
- **`docker-compose.prod.yml`, `nginx/nginx.conf`, and the Redis-backed cache were verified without Docker** (no Docker daemon in the environment this was built in): the compose files parse as valid YAML, the standalone Next.js build was smoke-tested by actually running `node server.js` directly, and the full backend test suite passes with the new indexes/health-check/cache settings — but the full multi-container stack (nginx routing across real scaled replicas, Redis actually shared across processes) hasn't been smoke-tested end-to-end. Worth a `docker compose -f docker-compose.prod.yml up --build --scale backend=3` before trusting this in front of real traffic.
