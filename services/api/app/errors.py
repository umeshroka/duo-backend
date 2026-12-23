"""Send errors as {"error": "..."}, the shape the current website reads.

FastAPI's own errors look like {"detail": "..."}; the website's fetch code
checks data.error, so every HTTPException is rewritten into the Express shape.
"""

import logging
from contextlib import contextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("duo.api")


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


@contextmanager
def express_catch(message: str):
    """Like the try/catch around every Express route.

    Planned answers (an HTTPException such as 401 or 409) pass through as they
    are; anything unexpected becomes 500 {"error": message}, the same message
    the Express route sends from its catch block.
    """
    try:
        yield
    except StarletteHTTPException:
        raise
    except Exception as error:
        logger.exception("%s", message)
        raise HTTPException(status_code=500, detail=message) from error
