# Duo API (services/api)

The new Python web API, built with FastAPI. It will replace the Express app at the
repo root (P0-6). So far it has a health check, the sign-in basics (passwords and
login tokens that work exactly like Express, in `app/security.py`), the database
connection (`app/db.py`), and the first endpoints, answering exactly like Express
(same requests, answers, messages and status codes):

- `GET /`, the text "Duo API is running!" (`app/main.py`)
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
`/artists` and `/artists/featured` show only artists with at least one work on display, a
deliberate difference from Express. An artwork also has `pieces`, which Express does not
send: how many pieces it is made of (2 for a couplet). `heightCm` and `widthCm` are the size
of one piece.

Every saved enquiry is also emailed to Umesh through Resend (`app/notify.py`), after the
visitor has their answer. If the email fails, the enquiry is still saved and the log says
which one.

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

## Try the current website against this API

This runs the website from `duo-frontend` on your computer, talking to this API instead of
Express. Nothing on the live site changes.

1. Point this API at a migrated local or test database (never the live one), set a made-up
   `JWT_SECRET`, and start it. In the terminal where you activated `.venv`:

   ```
   export DATABASE_URL=<your local or test database address>
   export JWT_SECRET=any-made-up-text-of-32-characters-or-more
   uvicorn app.main:app --reload --port 8000
   ```

   (Windows PowerShell: `$env:DATABASE_URL="..."` instead of `export DATABASE_URL=...`.)
2. In the `duo-frontend` folder, make a file named `.env.local` (git ignores it) with this
   one line, with no slash at the end:

   ```
   VITE_BACK_END_SERVER_URL=http://localhost:8000
   ```

3. Still in `duo-frontend`, run `npm install`, then `npm run dev`, and open the address it
   prints (usually http://localhost:5173). Restart it whenever you change `.env.local`.
4. Browse every page, sign up, edit the profile and send an enquiry. The AI Playground page
   will not work: it is being removed, so this API does not have it.

To go back, delete `.env.local` and restart `npm run dev`. A login token made with one
`JWT_SECRET` is refused by an API using another, so sign out and in again after switching.

The API answers pages from any web address (CORS), as Express does. The fields each page
reads are listed and checked in `tests/test_frontend.py`.

## Settings

- `JWT_SECRET`: the secret that signs login tokens. It must be the same value Express
  uses, or tokens from the current site stop working. Set it in your shell or the host's
  settings; never commit it. Not needed for the health check or the tests.
- `DATABASE_URL`: the Postgres address (Supabase in production). Read the first time an
  endpoint needs the database, so the health check runs without it. Locally, point it at
  a local database you migrated with `python db/migrate.py <database-url>`; never commit it.
- `RESEND_API_KEY`, `ENQUIRY_EMAIL_FROM`, `ENQUIRY_EMAIL_TO`: the Resend key, the sender
  (an address on a domain verified in Resend) and the inbox that receives enquiries. While
  any is missing, enquiries are saved as usual, no email is sent and a warning is logged.
  Never commit the key.

## Run the tests

The tests need a local Postgres 16 with the pgvector extension (no real credentials).
Each run makes its own throwaway database on it, applies every file in `db/migrations`,
and drops it at the end. Set `TEST_DATABASE_URL` to the server's admin address if it is
not the default `postgresql://postgres:postgres@localhost:5432/postgres`, then:

```
pytest
```

Login tests use a made-up secret, plus a password hash and tokens made by the Express
libraries with made-up values. Emails go to a fake sender; no test sends a real one.
