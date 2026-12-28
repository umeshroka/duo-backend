# Duo API (services/api)

The new Python web API, built with FastAPI. It will replace the Express app at the
repo root (P0-6). So far it has a health check, the sign-in basics (passwords and
login tokens that work exactly like Express, in `app/security.py`), the database
connection (`app/db.py`), and the first endpoints, answering exactly like Express
(same requests, answers, messages and status codes):

- `POST /auth/sign-up`, `POST /auth/sign-in` (`app/routers/auth.py`)
- `GET`, `PUT`, `DELETE /users/profile`, with a login token (`app/routers/users.py`)
- `GET /artists`, `/artists/featured`, `/artists/{id}` (`app/routers/artists.py`)
- `GET /artworks`, `/artworks/{id}` (`app/routers/artworks.py`)
- `GET /editorials`, `/editorials/{id}` (`app/routers/editorials.py`)
- `GET /masterclasses` (`app/routers/masterclasses.py`)
- `GET /services` (`app/routers/services.py`)
- `POST /artwork-enquiries`, `/service-enquiries`, `/masterclass-enquiries`, with a login
  token (`app/routers/enquiries.py`)

Artists and artworks are rebuilt from the new tables under today's field names
(`app/catalogue.py`). Only works and images cleared for display are ever served.

The email to Umesh on every enquiry follows in a later chunk.

## Run it locally (port 8000, so it does not clash with Express on 3000)

From this folder (`services/api`):

```
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

Then open http://localhost:8000/health (should show `{"status":"ok"}`) or
http://localhost:8000/docs for the interactive list of endpoints.

## Settings

- `JWT_SECRET`: the secret that signs login tokens. It must be the same value Express
  uses, or tokens from the current site stop working. Set it in your shell or the host's
  settings; never commit it. Not needed for the health check or the tests.
- `DATABASE_URL`: the Postgres address (Supabase in production). Read the first time an
  endpoint needs the database, so the health check runs without it. Locally, point it at
  a local database you migrated with `python db/migrate.py <database-url>`; never commit it.

## Run the tests

The tests need a local Postgres 16 with the pgvector extension (no real credentials).
Each run makes its own throwaway database on it, applies every file in `db/migrations`,
and drops it at the end. Set `TEST_DATABASE_URL` to the server's admin address if it is
not the default `postgresql://postgres:postgres@localhost:5432/postgres`, then:

```
pytest
```

Login tests use a made-up secret, plus a password hash and tokens made by the Express
libraries with made-up values.
