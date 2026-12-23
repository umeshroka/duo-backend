"""Read a request's JSON body the way Express's express.json() does.

Express gives every route req.body: the parsed JSON object when the request
says it is JSON, otherwise an empty object {}. Routes then pick out the fields
they want; a missing field is simply undefined. This keeps that behaviour, so
the Python endpoints answer exactly like the Express ones (FastAPI's own
field checking would answer 422 {"detail": ...}, which the website never sees
from Express).
"""

import json

from fastapi import HTTPException, Request


async def json_body(request: Request) -> dict:
    """The request's JSON object, or {} when there is none (like req.body)."""
    if "application/json" not in request.headers.get("content-type", ""):
        return {}
    raw = await request.body()
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        # Express answers a broken JSON body with 400 (as an HTML page).
        raise HTTPException(status_code=400, detail="Invalid JSON")
    # A JSON list or plain value has none of the named fields, like {} in Express.
    return data if isinstance(data, dict) else {}


def is_truthy(value) -> bool:
    """JavaScript's idea of true: everything except false, 0, "", null and undefined."""
    if value is None or value is False:
        return False
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value != 0 and value == value  # NaN is also false in JavaScript
    if isinstance(value, str):
        return value != ""
    return True  # true, and any list or object, even an empty one
