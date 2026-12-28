"""The FastAPI application: the object uvicorn serves.

Run it from services/api with:
    uvicorn app.main:app --reload --port 8000

The root text, a health check, sign-up and sign-in, the user profile, artists, artworks,
editorials, masterclasses, services and the three enquiry forms, which also
email Umesh (app/notify.py). The database connection is in app/db.py.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from app.db import close_pool
from app.errors import add_error_handlers
from app.routers import (
    artists,
    artworks,
    auth,
    editorials,
    enquiries,
    masterclasses,
    services,
    users,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Nothing to do at start: the database pool opens on first use.
    yield
    # When the app stops, close the database connections cleanly.
    close_pool()


app = FastAPI(
    title="Duo API",
    description="Marketplace and valuation API for Duo (duo.myagdi.io).",
    version="0.1.0",
    lifespan=lifespan,
)
# Errors go out as {"error": "..."}, like Express, because the website reads that.
add_error_handlers(app)
# The website lives at another address than this API, and browsers block that
# unless the API allows it (CORS). Allow every website, like Express's cors().
# This opens nothing private: protected addresses still need a login token.
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)
# Sign-up and sign-in (/auth/...) and the signed-in user's profile (/users/profile).
app.include_router(auth.router)
app.include_router(users.router)
# The public catalogue (/artists/... and /artworks/...).
app.include_router(artists.router)
app.include_router(artworks.router)
# Articles, classes and services the website lists.
app.include_router(editorials.router)
app.include_router(masterclasses.router)
app.include_router(services.router)
# Enquiries from signed-in visitors (/artwork-enquiries and the other two).
app.include_router(enquiries.router)


@app.get("/", response_class=HTMLResponse)
def root() -> str:
    """The same short text Express shows at its root address."""
    return "Duo API is running!"


@app.get("/health")
def health() -> dict[str, str]:
    """Answer 'ok' so Railway and the tests can check the API is up.

    Touches no database, so it stays fast and never needs credentials.
    """
    return {"status": "ok"}
