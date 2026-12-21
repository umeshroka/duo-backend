# Duo API (services/api)

The new Python web API, built with FastAPI. It will replace the Express app at the
repo root (P0-6). For now it only has a health check.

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

## Run the tests

```
pytest
```

No database or credentials are needed.
