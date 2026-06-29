"""
Shared pytest fixtures for the MeetingMind AI test suite.

Uses the real PostgreSQL database (same as dev).  Each test function gets a
fresh user/workspace via UUID-suffixed data so tests never conflict, even
when run repeatedly against the same DB.

The session-scoped TestClient runs the FastAPI lifespan once (starts the
background job worker).  Function-scoped fixtures create unique data per test.
"""
import os

# Must be set before any app module is imported so the rate limiter reads it
# at module initialisation time and disables itself for the test session.
os.environ["TESTING"] = "true"

import struct
import uuid as _uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app

# ── helpers ─────────────────────────────────────────────────────────────────

def _uid() -> str:
    return _uuid.uuid4().hex[:10]


def _minimal_wav() -> bytes:
    """44-byte WAV file with 0 audio samples — valid enough for format checks."""
    return struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36,
        b"WAVE",
        b"fmt ", 16,
        1, 1,        # PCM, mono
        16000, 32000,
        2, 16,
        b"data", 0,
    )


# ── session-scoped client ────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def client():
    """One TestClient for the whole test session (lifespan runs once)."""
    with TestClient(app) as c:
        yield c


# ── per-test user / workspace fixtures ──────────────────────────────────────

@pytest.fixture
def user(client):
    """Register a fresh user; return dict with token, id, headers."""
    email = f"u_{_uid()}@test.com"
    pwd = "Password123!"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": pwd, "first_name": "Test", "last_name": "User"},
    )
    assert r.status_code == 201, r.text
    data = r.json()
    return {
        "email": email,
        "password": pwd,
        "token": data["access_token"],
        "id": data["user"]["id"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }


@pytest.fixture
def other_user(client):
    """A second registered user with no shared workspaces."""
    email = f"o_{_uid()}@test.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "first_name": "Other", "last_name": "User"},
    )
    assert r.status_code == 201, r.text
    data = r.json()
    return {
        "email": email,
        "password": "Password123!",
        "token": data["access_token"],
        "id": data["user"]["id"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }


@pytest.fixture
def workspace(client, user):
    """Create a workspace for `user`; return dict with id, name, ws_headers."""
    r = client.post(
        "/api/v1/workspaces",
        headers=user["headers"],
        json={"name": "Test Workspace", "slug": f"ws-{_uid()}"},
    )
    assert r.status_code == 201, r.text
    ws = r.json()
    return {
        **ws,
        "ws_headers": {**user["headers"], "X-Workspace-ID": ws["id"]},
    }


# expose helpers so test modules can import them
def minimal_wav() -> bytes:
    return _minimal_wav()


def uid() -> str:
    return _uid()
