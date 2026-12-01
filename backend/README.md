# backend — KrishiMitra AI core API (P2)

FastAPI + PostgreSQL. Serves farmers, farms, weekly observations, harvest
reports, pruning events, and disease risk from the `risk_engine`.

## Setup (one-time)

```bash
cd ~/Desktop/Farming/KrishiMitra-AI
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt       # also installs risk_engine (editable)
docker compose -f backend/docker-compose.yml up -d --wait  # Postgres 16 on 127.0.0.1:5433
```

## Run

```bash
cd ~/Desktop/Farming/KrishiMitra-AI/backend
../.venv/bin/python -m app.migrate                        # apply pending DB migrations
../.venv/bin/uvicorn app.main:create_app --factory --reload
```

Open **http://127.0.0.1:8000/docs** for interactive API docs. You can try
every endpoint from there.

Tests (use a throwaway `krishimitra_test` DB in the same container):

```bash
../.venv/bin/python -m pytest -q
```

## Endpoints

| Area | Endpoints |
|---|---|
| Meta | `GET /health` · `GET /reference/districts` · `GET /reference/crops` |
| Farmers | `POST/GET /farmers` (`?district=&q=`) · `GET/PATCH/DELETE /farmers/{id}` · `GET /farmers/by-mobile/{mobile}` · `GET /farmers/{id}/farms` |
| Farms | `POST/GET /farms` (`?farmer_id=`) · `GET/PATCH/DELETE /farms/{id}` |
| Weekly observations | `POST/GET /observations` (`?farm_id=&farmer_id=&date_from=&date_to=`) · `GET/PATCH/DELETE /observations/{id}` |
| Harvest reports | `POST/GET /harvests` (same filters) · `GET/PATCH/DELETE /harvests/{id}` |
| Prunings | `POST/GET /prunings` (`?farm_id=`) · `GET/PATCH/DELETE /prunings/{id}` |
| Risk | `GET /farms/{id}/risk` · `GET /risk/forecast?district=nashik&pruning_date=…` |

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

## Not yet

- Auth (P2 roadmap item). Every endpoint is open, so run it on localhost only.
- Forms → DB ingest of the collected Google Sheets responses.
- Alerts table + scheduled risk runs + WhatsApp delivery.
