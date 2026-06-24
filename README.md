# Task Manager with Email Reminders

A full-stack task manager: users sign up, log in, and manage personal tasks
(create, read, update, delete) through a Django REST Framework API consumed by
a vanilla-JavaScript frontend. A scheduled job emails users when a task is due
soon or overdue.

- **Backend:** Django 5 + Django REST Framework, token authentication.
- **Frontend:** HTML/CSS + vanilla JS (`fetch`), no framework, no page reloads for core actions.
- **Email:** `EmailMultiAlternatives` (plain + HTML), driven by a management command.
- **DB:** SQLite in dev, Postgres in production (via `DATABASE_URL`).

---

## Table of contents
1. [Features](#features)
2. [Tech stack](#tech-stack)
3. [Quick start](#quick-start)
4. [API reference](#api-reference)
5. [Email reminders — how to test](#email-reminders--how-to-test)
6. [Frontend](#frontend)
7. [Running the tests](#running-the-tests)
8. [Caching note (stretch goal)](#caching-note-stretch-goal)
9. [Deployment](#deployment)
10. [Project structure](#project-structure)
11. [Design decisions & rationale](#design-decisions--rationale)

---

## Features

- **Auth:** signup, login (returns a token), logout (invalidates the token).
- **Tasks:** full CRUD, each scoped to the owning user.
- **Filtering & search:** by `status`, `priority`, and free-text `search` (title/description) using `Q` objects.
- **Quick complete:** a dedicated `PATCH .../complete/` endpoint for the one-click toggle.
- **Validation:** title required (non-blank); due date can't be in the past on creation.
- **Permissions:** enforced server-side — a user can only see/edit/delete their own tasks.
- **Email reminders:** a management command emails users about tasks due within a configurable window (default 24h) or already overdue, and won't email the same task twice.
- **Pagination** on the task list (10/page).
- **Opt-in caching** on the list endpoint (off by default — see the [caching note](#caching-note-stretch-goal)).

---

## Tech stack

| Layer    | Choice |
|----------|--------|
| Language | Python 3.10+ (developed on 3.12) |
| Backend  | Django 5.2, Django REST Framework 3.17 |
| Auth     | DRF `TokenAuthentication` (`rest_framework.authtoken`) |
| Database | SQLite (dev) · PostgreSQL (prod, via `dj-database-url`) |
| Email    | Django `EmailMultiAlternatives`; console backend in dev, SMTP in prod |
| Frontend | HTML, CSS, vanilla JS (`fetch`) |
| Static   | WhiteNoise (production) |
| Server   | Gunicorn (production) |

---

## Quick start

```bash
# 1. Clone and enter the project
git clone <your-repo-url> task-manager && cd task-manager

# 2. Create and activate a virtualenv
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. (Optional) configure environment — runs fine with no .env
cp .env.example .env

# 5. Create the database schema
python manage.py migrate

# 6. (Optional) create an admin user to browse /admin/
python manage.py createsuperuser

# 7. Run the dev server
python manage.py runserver
```

Then open **http://127.0.0.1:8000/** — sign up, and you're on the dashboard.

> No configuration is required for local development: the app ships with safe
> defaults (SQLite database, console email backend, dev secret key). A `.env`
> is only needed to change behaviour or for production.

---

## API reference

Base URL: `/api`. All task endpoints require an `Authorization: Token <token>`
header. A ready-to-run request collection lives in [`api.http`](api.http).

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/signup/` | Create an account, returns a token |
| POST | `/api/login/` | Exchange credentials for a token |
| POST | `/api/logout/` | Invalidate the caller's token |
| GET | `/api/tasks/` | List the user's tasks (filter: `?status=`, `?priority=`, `?search=`) |
| POST | `/api/tasks/` | Create a task |
| GET | `/api/tasks/{id}/` | Retrieve one task |
| PUT/PATCH | `/api/tasks/{id}/` | Update a task |
| DELETE | `/api/tasks/{id}/` | Delete a task |
| PATCH | `/api/tasks/{id}/complete/` | Mark a task complete (lightweight toggle) |

### Examples

**Sign up**
```http
POST /api/signup/
Content-Type: application/json

{ "username": "alice", "email": "alice@example.com", "password": "s3curePass!" }
```
```json
201 Created
{ "token": "b8d6e9a245a0384aea7caa766df4051d8fa15edb",
  "user": { "id": 1, "username": "alice", "email": "alice@example.com" } }
```

**Create a task** (send the token from signup/login)
```http
POST /api/tasks/
Authorization: Token b8d6e9a2...
Content-Type: application/json

{ "title": "Write progress report", "description": "Cover Q2",
  "due_date": "2030-01-01T17:00:00Z", "priority": "high", "status": "pending" }
```
```json
201 Created
{ "id": 1, "title": "Write progress report", "description": "Cover Q2",
  "due_date": "2030-01-01T17:00:00Z", "priority": "high", "priority_display": "High",
  "status": "pending", "status_display": "Pending", "is_overdue": false,
  "reminder_sent": false, "created_at": "2026-06-22T16:18:34Z",
  "updated_at": "2026-06-22T16:18:34Z" }
```

**List with filters**
```http
GET /api/tasks/?status=pending&priority=high&search=report
Authorization: Token b8d6e9a2...
```
```json
200 OK
{ "count": 1, "next": null, "previous": null, "results": [ { "id": 1, ... } ] }
```

**Mark complete**
```http
PATCH /api/tasks/1/complete/
Authorization: Token b8d6e9a2...
```
```json
200 OK
{ "id": 1, "status": "completed", "status_display": "Completed", ... }
```

Validation and auth errors return DRF's standard shapes, e.g.:
```json
400 Bad Request   { "due_date": ["Due date cannot be in the past."] }
401 Unauthorized  { "detail": "Authentication credentials were not provided." }
```

---

## Email reminders — how to test

The reminder logic lives in a management command so it can be run on demand and
scheduled in production.

```bash
# See who WOULD be emailed, without sending anything or changing the DB:
python manage.py send_due_reminders --dry-run

# Actually send (dev uses the console backend, so emails print to the terminal):
python manage.py send_due_reminders

# Look 48 hours ahead instead of the default 24:
python manage.py send_due_reminders --window 48
```

What it does:
1. Selects tasks where `due_date <= now + window` (covers *due soon* **and** *overdue*), that are **not** completed and **not** already reminded (`reminder_sent=False`).
2. Sends each user a multipart email (plain text + styled HTML) via `EmailMultiAlternatives`.
3. Sets `reminder_sent=True` so the same task is never emailed twice.

**Try it locally:** create a task due in the past via the Django shell, then run the command:
```bash
python manage.py shell -c "from django.contrib.auth import get_user_model; \
from django.utils import timezone; from datetime import timedelta; from tasks.models import Task; \
u=get_user_model().objects.first(); \
Task.objects.create(user=u, title='Overdue demo', due_date=timezone.now()-timedelta(hours=1))"
python manage.py send_due_reminders
```
The email (plain + HTML) prints to your console.

**Running it on a schedule in production** — the command is the unit of work; a
scheduler triggers it. Pick one:
- **Cron** (most platforms / a plain VM): `0 * * * * cd /app && python manage.py send_due_reminders`
- **Render Cron Job / Railway cron:** a separate scheduled service running the same command (see `render.yaml`).
- **Celery beat:** wrap the command body in a periodic task if you already run Celery.

Hourly is a sensible cadence for a 24-hour window. The job is **idempotent** —
running it twice does no harm because `reminder_sent` gates re-sends.

To send real email (e.g. Gmail), set the SMTP variables in `.env` (see
`.env.example`); use a Gmail **App Password**, not your account password.

---

## Frontend

Two pages, served by Django and talking to the API with `fetch`:

- **`/`** — login / signup (tabbed). On success the token + user are stored in `localStorage`.
- **`/dashboard/`** — lists tasks color-coded by priority and status, with:
  - an **Add task** form (POST, then refresh — no page reload),
  - per-task **Complete** (PATCH) and **Delete** (DELETE) buttons,
  - **All / Pending / In Progress / Completed** filter buttons,
  - a debounced **search** box.

The shared `fetch` wrapper ([`api.js`](frontend/static/js/api.js)) attaches the
token, parses JSON/errors, and bounces to login on `401`. Task fields are
rendered with `textContent` (never `innerHTML`), so a title like
`<script>…</script>` is shown as literal text — no XSS.

---

## Running the tests

```bash
python manage.py test
```
26 tests cover auth, per-user isolation (one user can't see/touch another's
tasks), validation, the complete action, filtering/search, and every branch of
the reminder command (overdue, due-soon, completed, already-sent, no-email,
dry-run).

---

## Caching note (stretch goal)

The list endpoint *can* be cached, but it's **disabled by default**
(`TASKS_LIST_CACHE_SECONDS=0`) on purpose. A per-user task list changes on every
create/complete/delete, so caching it risks showing stale data right after the
user acts. Two things make the demo safe when you do enable it (set it to e.g.
`10`):

1. **Short TTL** — staleness is bounded to a few seconds.
2. **`vary_on_headers("Authorization")`** — this is the important one.
   `cache_page` keys the cache on the **URL only** by default, so without
   varying on the auth token, user A could be served user B's cached task list.
   Varying on `Authorization` gives each user a separate cache entry.

The takeaway (and a good interview point): caching a frequently-mutated,
per-user endpoint is usually the wrong call; the feature exists here to show the
mechanism *and* the reasoning for keeping it off.

---

## Deployment

Configured for **Render** (`render.yaml` blueprint) or **Railway** (`Procfile`).
Both serve the API and the static frontend from the same Django app; WhiteNoise
serves the compressed, hash-versioned static files.

1. Push to GitHub.
2. On Render: *New → Blueprint*, point at the repo. It provisions a web service
   + Postgres, generates `DJANGO_SECRET_KEY`, sets `DJANGO_DEBUG=False`, and runs
   `build.sh` (install → collectstatic → migrate).
3. For email, set `DJANGO_EMAIL_BACKEND` + SMTP vars in the dashboard.
4. For scheduled reminders, add a **Cron Job** running `python manage.py send_due_reminders`.

For Postgres, uncomment `psycopg2-binary` in `requirements.txt` and set
`DATABASE_URL` (Render/Railway inject it automatically).

---

## Project structure

```
task-manager/
├── config/                 # project settings, root urls, wsgi
│   ├── settings.py
│   └── urls.py
├── accounts/               # auth: signup / login / logout
│   ├── serializers.py      # SignupSerializer (password validation), LoginSerializer
│   └── views.py
├── tasks/                  # the core domain
│   ├── models.py           # Task model (priority/status choices, reminder_sent)
│   ├── serializers.py      # validation + read-only owner/reminder fields
│   ├── permissions.py      # IsOwner (object-level)
│   ├── views.py            # TaskViewSet (CRUD, filtering, complete action)
│   ├── urls.py             # DRF router
│   ├── management/commands/send_due_reminders.py
│   ├── templates/tasks/email/   # reminder.txt + reminder.html
│   └── tests.py
├── frontend/
│   ├── templates/          # index.html (auth), dashboard.html
│   └── static/{css,js}/    # style.css, api.js, auth.js, dashboard.js
├── requirements.txt
├── render.yaml · Procfile · build.sh   # deployment
└── api.http                # runnable request collection
```

---

## Design decisions & rationale

*Short answers to the "why did you build it this way?" questions an interviewer
asks.*

- **Why DRF?** It gives serializers (validation + JSON I/O), viewsets/routers
  (consistent RESTful routes with little code), pluggable auth, and
  permission classes — so the code stays about *my* domain logic, not HTTP
  plumbing.

- **Why token auth over JWT or sessions?** Sessions + CSRF are awkward for a
  `fetch`-based client. Tokens are dead simple: log in once, store the token,
  send it as a header. Plain DRF tokens (vs JWT) need no extra dependency and
  are trivial to revoke — logout just deletes the token. JWT would add value
  for stateless/multi-service setups; this app doesn't need that yet.

- **How is per-user isolation enforced?** Two layers. `get_queryset()` filters
  every query to `request.user`, so another user's task simply isn't in the set
  (a foreign id returns **404**, not 403 — it doesn't leak that the row exists).
  On top of that, an `IsOwner` object-permission is a belt-and-braces check. The
  owner is always set from the request in `perform_create`, never trusted from
  the request body.

- **Why a separate `complete` action?** The dashboard's one-click toggle
  shouldn't have to PUT the whole object just to flip one field. A focused
  `PATCH .../complete/` is clearer, smaller, and harder to misuse.

- **Why the `reminder_sent` flag?** It makes the email job idempotent — the
  natural alternative (re-query and resend) would spam users every time the
  scheduler fires. When a task's due date changes, the serializer resets the
  flag so a fresh reminder can go out for the new date.

- **Why `Q` objects for filtering/search?** They compose: each optional filter
  is AND-ed onto one query object, and search becomes an OR across title and
  description — without a branching maze of `if param: qs = qs.filter(...)`.

- **Why a management command for emails (not a request)?** Reminders are
  time-driven, not user-driven — nobody clicks a button to receive one. A
  command is the unit of work; a scheduler (cron/Celery beat) decides *when*.
  This also keeps the logic fully testable by calling it directly.

- **Why `EmailMultiAlternatives`?** It sends both a plain-text and an HTML body
  in one message, so clients that block HTML still get a readable email.
```
