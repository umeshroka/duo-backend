# Duo API (services/api)

The new Python web API, built with FastAPI. It will replace the Express app at the
repo root (P0-6). So far it has a health check and the sign-in basics (passwords and
login tokens that work exactly like Express, in `app/security.py`); the endpoints follow.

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

## Run the tests

```
pytest
```

No database or credentials are needed: the tests use a made-up secret, plus a password
hash and tokens made by the Express libraries with made-up values.
