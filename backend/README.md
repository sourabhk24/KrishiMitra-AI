# backend — KrishiMitra AI core API (P2)

FastAPI + PostgreSQL. Serves farmers, farms, weekly observations, harvest
reports, pruning events, and disease risk from the `risk_engine`.

## Setup (one-time)

```bash
cd ~/Desktop/Farming/KrishiMitra-AI
python3 -m venv .venv
(cd backend && ../.venv/bin/pip install --no-cache-dir -r requirements.txt)   # run from backend/: installs ../risk_engine (editable)

mkdir -p backend/.pgdata                                   # DB files live here (git-ignored)
docker compose -f backend/docker-compose.yml up -d --wait  # Postgres 16 on 127.0.0.1:5433

echo "JWT_SECRET=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')" >> backend/.env

cd backend
../.venv/bin/python -m app.migrate
../.venv/bin/python -m app.users create <your-name> --role admin   # asks for a password
```

## Run

```bash
cd ~/Desktop/Farming/KrishiMitra-AI/backend
../.venv/bin/python -m app.migrate                        # apply pending DB migrations
../.venv/bin/uvicorn app.main:create_app --factory --reload
```

- **http://127.0.0.1:8000/tester**: simple browser page. Log in, then go
  through steps 1–6. Admins also get a **Users** panel.
- **http://127.0.0.1:8000/docs**: Swagger. Click **Authorize** and enter
  your username and password.

## Login & roles

| Role | Can |
|---|---|
| `viewer` | read everything |
| `staff` | read + create/update/delete farm data |
| `admin` | everything, plus manage users (`/auth/users`), run the alert job and import Forms responses |

- **Open endpoints** (no login): `/health`, `/auth/token`, `/tester`,
  `/docs`. Everything else needs `Authorization: Bearer <token>`.
- **Login:** `POST /auth/token` (form fields `username` and `password`)
  returns a JWT valid for 8 h (`ACCESS_TOKEN_MINUTES`).
- **Passwords** are stored as salted scrypt hashes and never logged. The
  CLI asks at a hidden prompt, so passwords stay out of shell history.
- **Immediate effect:** every request re-checks the user in the DB, so
  disabling a user or changing their role works at once, even on tokens
  already issued.
- **No lockout:** an admin can't disable or demote themselves.
- **User CLI:** `python -m app.users create|list|set-password|deactivate|activate`.
- **Tester page** keeps the token in `sessionStorage`, so closing the tab
  logs you out.
- **Not yet:** login rate-limiting and farmer OTP login.

## Removing everything from this machine

`bash ../scripts/cleanup-laptop.sh` lists everything this project put on
the machine: the Docker container and image, `.venv`, the pip cache,
Claude Code data, the clasp login and the project folder. Add `--run` to
delete them; it asks before each step.

Tests (use a throwaway `krishimitra_test` DB in the same container):

```bash
../.venv/bin/python -m pytest -q
```

## Endpoints

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/token` · `GET /auth/me` · `POST /auth/me/password` · `GET/POST /auth/users` · `PATCH /auth/users/{username}` (admin) |
| Meta | `GET /health` · `GET /reference/districts` · `GET /reference/crops` |
| Farmers | `POST/GET /farmers` (`?district=&q=`) · `GET/PATCH/DELETE /farmers/{id}` · `GET /farmers/by-mobile/{mobile}` · `GET /farmers/{id}/farms` |
| Farms | `POST/GET /farms` (`?farmer_id=`) · `GET/PATCH/DELETE /farms/{id}` |
| Weekly observations | `POST/GET /observations` (`?farm_id=&farmer_id=&date_from=&date_to=`) · `GET/PATCH/DELETE /observations/{id}` |
| Harvest reports | `POST/GET /harvests` (same filters) · `GET/PATCH/DELETE /harvests/{id}` |
| Prunings | `POST/GET /prunings` (`?farm_id=`) · `GET/PATCH/DELETE /prunings/{id}` |
| Risk | `GET /farms/{id}/risk` · `GET /risk/forecast?district=nashik&pruning_date=…` |
| Forms import | `POST /ingest/{registration\|weekly}` (CSV upload, admin, `?dry_run=`) · `GET /ingest/rejects` (`?form=`) |
| Farmer app | `/app` (page) · `POST /farmer/login` · `GET /farmer/me` · `GET /farmer/farms/{id}/risk` · `GET /farmer/alerts` · `GET /farmer/weekly-form` · `GET\|POST /farmer/observations` · `POST /farmer/prunings` (farmer token) |
| Alerts | `POST /alerts/run` · `GET /alerts` (`?farm_id=&farmer_id=&status=`) · `GET /farms/{id}/assessments` (`?date_from=&level=`) |

Lists are paginated with `?limit=` (default 50, max 500) and `?offset=`.

## Design

```
db/schema.sql + db/migrations/*.sql   ← single source of truth for columns
        │  python -m app.migrate
        ▼
   PostgreSQL ──reflect──► app/db.py ──► app/schemas.py (Create/Update/Read models generated per table)
                                              │
                                              ▼
                                  app/routers/*  (thin; generic CRUD in app/crud.py)
```

- **No duplicated column lists.** Tables are reflected at startup and the
  API models are generated from them. A new migration that adds a column
  shows up in the API and `/docs` automatically.
- **Field names = form `field` names = DB columns.** API payloads use the
  same names as the Google Forms and the codebook.
- **Validation:** pydantic checks types, required fields, unknown fields
  (rejected) and mobile/PIN patterns (same regexes as `Validators.js`).
  The DB enforces the rest; its errors become clear 4xx responses:
  duplicate → `409`, unknown district/crop/farmer → `422`, CHECK violation → `422`.
- **IDs:** the database issues `KMF00001` (farmer) / `KMP00001` (farm), so
  the API and the future Forms ingest share one counter.
- **Risk:** `/farms/{id}/risk` uses the farm's lat/long (falling back to
  its farmer's district), plus the most recent pruning on or before today.
  Weather comes live from Open-Meteo.

## Importing Google Forms responses

```bash
../.venv/bin/python -m app.ingest registration ~/Downloads/registration.csv --dry-run   # preview
../.venv/bin/python -m app.ingest registration ~/Downloads/registration.csv
../.venv/bin/python -m app.ingest weekly ~/Downloads/weekly.csv
../.venv/bin/python -m app.ingest rejects                  # what is waiting, and why
```

Download each form's responses as CSV: in the form, open **Responses** →
⋮ → **Download responses (.csv)**, or use **File → Download → CSV** in the
linked Sheet. Upload the **whole** export every time. The same import is
`POST /ingest/{form}` (admin) in `/docs`.

- **Order:** Registration first. It creates the farmer (`KMF…`) and their
  farm (`KMP…`), and reads lat/long from a pasted Maps link if it has one.
- **Columns** are matched by question title, using
  `google_forms/definitions/*.js`. If the form gains a question that isn't
  in the definitions, the whole file is refused with the unknown titles.
- **Matching weekly rows:** by `mobile_number` (the Weekly form's
  registration-mobile question), and to the farmer's farm when they have
  exactly one. With several farms the row is imported without a farm
  (shown as a warning).
- **Pruning:** the Weekly form's last pruning date and type are also
  stored in `prunings` (once per farm × date), which the risk engine reads.
  A pruning date after the submission date is skipped with a warning.
- **Columns** are matched ignoring spaces and line breaks, because Forms
  may store the title's line break as a space or drop it.
- **No duplicates:** each response's id is a hash of form + timestamp +
  mobile, so importing the same or a newer export skips what is already in.
- **Held back:** a response with no matching farmer, a bad value or a
  second registration for the same mobile goes to `ingest_rejects` with
  the reason. Each later import retries them, so a weekly row goes in once
  its farmer's registration has been imported.
- **Dates:** `01/02/2026` is read as day/month unless the file shows
  otherwise (a day above 12). Pass `--date-order mdy` to override.
  Timestamps without a time zone are taken as IST.

## Demo data (until real responses arrive)

```bash
../.venv/bin/python -m app.demo create     # made-up farmers + weekly responses → krishimitra_demo
../.venv/bin/python -m app.demo replay     # this season's real weather through the alert job
DATABASE_URL=postgresql+psycopg://krishimitra:krishimitra@127.0.0.1:5433/krishimitra_demo \
  ../.venv/bin/uvicorn app.main:create_app --factory --reload     # browse it in /tester
../.venv/bin/python -m app.demo drop       # delete it
```

- **Separate database.** Everything goes into `krishimitra_demo` in the
  same container. The real `krishimitra` database is only read, to copy
  your users so the same login works.
- **`create`** writes Google-Forms-shaped CSVs to `backend/.demo/`
  (git-ignored) and imports them with `app.ingest`: 24 farmers in
  Nashik/Sangli/Pune, weekly responses since 1 Oct (which report the
  last pruning), and each farm's back + forward pruning. It plants the
  usual mistakes (a second registration, a weekly response from an
  unregistered mobile). The same seed always gives the same data.
- **Fake numbers:** demo farmers use `99999 00001`, `99999 00002`, …
- **`replay`** runs the daily alert job for every day from the first
  forward pruning up to the latest archived weather. It uses the
  Open-Meteo archive (one call per ~10 km cell), and the "forecast" days
  are the weather that actually happened. Alerts are stored with channel
  `replay` and never sent. Each replay clears the previous results, then
  prints alerts per disease × month and district.

## Daily alerts

```bash
../.venv/bin/python -m app.alerts          # or POST /alerts/run, or step 6 on /tester
```

For every farm, the job runs the risk engine on live weather. It stores
every day × disease result in `risk_assessments` (re-runs overwrite, so
forecasts stay fresh). When a disease is **high**, it creates an `alerts`
row and sends it.

- **One alert per farm × disease per 7 days**, so a week-long high
  spell sends one message, not seven. Medium risk is stored but not sent.
- **Only farmers with `consent = true`** are messaged. Others get a
  `skipped` alert for the audit trail.
- **Recipient:** `whatsapp_number`, falling back to `mobile_number`.
- **No spray or dosage advice** in messages. The text says to inspect
  the vines and consult an advisor (architecture-review gap #4).
- **Sending:** set by `ALERT_SENDER` in `backend/.env` (or `--sender`).
  `log` (default) writes messages to the log and marks them `sent` with
  channel `log`. `manual` leaves them `pending` so you send them by hand
  (below). Real WhatsApp needs a
  WhatsApp Business account and a Meta-approved message **template**
  (businesses can't send free text first). Add a sender with the same
  `channel` + `send()` interface in `app/alerts.py`.
- **Resilience:** each farm runs in its own transaction. A farm with no
  location, a weather outage or a failed send is recorded and skipped;
  the rest of the run continues.

### Sending alerts by hand (`ALERT_SENDER=manual`)

Until the WhatsApp Business API is set up, you read and send each alert
yourself:

```bash
../.venv/bin/python -m app.alerts --sender manual     # or ALERT_SENDER=manual in .env
../.venv/bin/python -m app.outbox                     # one message per farmer + a wa.me link
../.venv/bin/python -m app.outbox --hold powdery_mildew   # leave a disease out for now
../.venv/bin/python -m app.outbox sent 12 13          # after sending
../.venv/bin/python -m app.outbox skip 14 --reason "checked: no disease on the farm"
```

The `wa.me` link opens WhatsApp (phone or WhatsApp Web) with the text
filled in; you still press send. Alerts are marked `sent` with channel
`manual` only when you run `sent`. Held alerts stay `pending`.

Schedule it daily, e.g. 06:00 IST, with `crontab -e`:

```
0 6 * * *  cd ~/Desktop/Farming/KrishiMitra-AI/backend && ../.venv/bin/python -m app.alerts >> alerts.log 2>&1
```

## Farmer app (`/app`)

A phone-sized web page for farmers, served by the API. No install: they
open the link (and can add it to the home screen). Marathi + English.

- **Risk:** this week's risk per disease for their vineyard, with the
  growth stage from their last pruning.
- **Alerts:** alerts already sent to them (`status = sent`; held or
  pending ones don't show).
- **Report:** the Weekly report. Questions come from
  `google_forms/definitions/WeeklyQuestions.js` and answers are converted
  like the Forms import, so rows look the same. Pruning and photo are
  left out (pruning has its own screen; photos come later).
- **Pruning:** record a pruning (feeds the risk engine).

Sign-in is mobile number + a 6-digit PIN you give out (no SMS costs):

```bash
../.venv/bin/python -m app.farmer_pins set KMF00003     # prints a new PIN once
../.venv/bin/python -m app.farmer_pins list
../.venv/bin/python -m app.farmer_pins revoke KMF00003
```

PINs are stored hashed in `farmer_logins` (not exposed by `/farmers`). Five
wrong PINs lock the sign-in for 15 minutes; `set` again unlocks it. A
farmer token lasts 30 days and only works on `/farmer/*`; staff tokens
don't work there.

To try it on a phone on the same Wi-Fi, start the API with
`--host 0.0.0.0` and open `http://<laptop-ip>:8000/app`. This is for
testing only: for real farmers, use the HTTPS hosting below.

## Hosting on Render + Neon (free)

The API and farmer app run on Render's free plan (`render.yaml` in the
repo root); the database is a free Neon Postgres. Both give HTTPS.

**Limits of the free plans:** the Render service sleeps after ~15 minutes
without visits and takes 30-60 s to wake. Neon's free database is small
(~0.5 GB) and also sleeps when idle (wakes in about a second). Fine for a
pilot. Check both sites for their current limits.

### 1. Neon (database)

1. Sign up at neon.tech (GitHub login is fine). Create a project:
   Postgres 16, region **AWS Asia Pacific (Singapore)**.
2. On the project dashboard, click **Connect**, turn **Connection pooling
   off** (the app keeps its own connections; the pooled endpoint doesn't
   suit them), and copy the connection string. It looks like
   `postgresql://neondb_owner:...@ep-....ap-southeast-1.aws.neon.tech/neondb?sslmode=require`.
   Keep it secret: it holds the database password.

### 2. Render (API + farmer app)

1. Sign up at render.com with GitHub and allow it to read the
   `KrishiMitra-AI` repository.
2. **New → Blueprint**, pick the repository. Render reads `render.yaml`
   and asks for `DATABASE_URL`: paste the Neon connection string.
   `JWT_SECRET` is generated for you.
3. Deploy. The first build takes a few minutes; the start command runs
   the migrations on Neon. The address is shown at the top, e.g.
   `https://krishimitra-api.onrender.com` (the name may get a suffix).
   Check `<address>/health`, then the farmer app at `<address>/app`.

Every merge to `main` deploys again automatically.

### 3. Admin user, data and daily work (from the laptop)

Commands run on your laptop reach Neon when `DATABASE_URL` is set in the
terminal (it overrides `backend/.env`). Use a separate terminal for this,
so you always know which database you're changing:

```bash
cd ~/Desktop/Farming/KrishiMitra-AI/backend
export DATABASE_URL='postgresql://...neon.tech/neondb?sslmode=require'   # this terminal → Neon

../.venv/bin/python -m app.users create sourabh --role admin    # a strong password: it's public now
../.venv/bin/python -m app.ingest registration ~/Downloads/registration.csv
../.venv/bin/python -m app.ingest weekly ~/Downloads/weekly.csv
../.venv/bin/python -m app.farmer_pins set KMF00001             # IDs on Neon start again from KMF00001

../.venv/bin/python -m app.alerts      # daily: risk run (alerts stay pending)
../.venv/bin/python -m app.outbox      # daily: send by hand, then `sent <ids>`
```

The laptop database isn't copied: import the Forms exports into Neon as
above. Close that terminal (or `unset DATABASE_URL`) to go back to the
laptop database.

**Public now:** `/docs`, `/tester`, `/app` and the login endpoints are
open to anyone with the address. Everything else needs a login; 5 wrong
passwords (or PINs) lock that account for 15 minutes. Use strong staff
passwords.

## Not yet

- WhatsApp sender (needs a Business account + approved template).
- Linking a held-back response to a farmer by hand (fix the data, then re-import).
