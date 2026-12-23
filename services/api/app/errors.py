"""Send errors as {"error": "..."}, the shape the current website reads.

FastAPI's own errors look like {"detail": "..."}; the website's fetch code
checks data.error, so every HTTPException is rewritten into the Express shape.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


async def _error_as_express(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail},
        headers=getattr(exc, "headers", None),
    )


def add_error_handlers(app: FastAPI) -> None:
    """Install the Express-style error shape on an app."""
    # Starlette's HTTPException also covers unknown addresses (404) and wrong methods (405).
    app.add_exception_handler(StarletteHTTPException, _error_as_express)
