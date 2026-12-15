"""Shared test setup: pytest hands `client` to any test that asks for it."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    # TestClient calls the app directly in memory: no server, no network.
    with TestClient(app) as test_client:
        yield test_client
