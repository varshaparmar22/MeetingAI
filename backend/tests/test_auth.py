"""Tests for /api/v1/auth/* endpoints."""
from tests.conftest import uid

BASE = "/api/v1/auth"


# ── health ───────────────────────────────────────────────────────────────────

def test_health_check(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


# ── register ─────────────────────────────────────────────────────────────────

def test_register_success(client):
    r = client.post(f"{BASE}/register", json={
        "email": f"r_{uid()}@test.com", "password": "Password123!",
        "first_name": "Ada", "last_name": "Test",
    })
    assert r.status_code == 201


def test_register_returns_token_and_user(client):
    email = f"r_{uid()}@test.com"
    r = client.post(f"{BASE}/register", json={
        "email": email, "password": "Password123!",
        "first_name": "Ada", "last_name": "Test",
    })
    data = r.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == email
    assert "id" in data["user"]
    assert "password" not in data["user"]
    assert "hashed_password" not in data["user"]


def test_register_sets_refresh_cookie(client):
    r = client.post(f"{BASE}/register", json={
        "email": f"r_{uid()}@test.com", "password": "Password123!",
        "first_name": "Ada", "last_name": "Test",
    })
    assert "refresh_token" in r.cookies


def test_register_duplicate_email_400(client):
    email = f"dup_{uid()}@test.com"
    payload = {"email": email, "password": "Password123!", "first_name": "A", "last_name": "B"}
    client.post(f"{BASE}/register", json=payload)
    r = client.post(f"{BASE}/register", json=payload)
    assert r.status_code == 400


def test_register_invalid_email_422(client):
    r = client.post(f"{BASE}/register", json={
        "email": "not-an-email", "password": "Password123!",
    })
    assert r.status_code == 422


def test_register_missing_password_422(client):
    r = client.post(f"{BASE}/register", json={"email": f"r_{uid()}@test.com"})
    assert r.status_code == 422


# ── login ─────────────────────────────────────────────────────────────────────

def test_login_success(client, user):
    r = client.post(f"{BASE}/login", json={"email": user["email"], "password": user["password"]})
    assert r.status_code == 200
    assert "access_token" in r.json()
    assert r.json()["token_type"] == "bearer"


def test_login_sets_refresh_cookie(client, user):
    r = client.post(f"{BASE}/login", json={"email": user["email"], "password": user["password"]})
    assert "refresh_token" in r.cookies


def test_login_wrong_password_400(client, user):
    r = client.post(f"{BASE}/login", json={"email": user["email"], "password": "WrongPass999!"})
    assert r.status_code == 400


def test_login_unknown_email_400(client):
    r = client.post(f"{BASE}/login", json={"email": "nobody@nowhere.com", "password": "Pass123!"})
    assert r.status_code == 400


# ── /me ───────────────────────────────────────────────────────────────────────

def test_get_me(client, user):
    r = client.get(f"{BASE}/me", headers=user["headers"])
    assert r.status_code == 200
    data = r.json()
    assert data["email"] == user["email"]
    assert data["id"] == user["id"]
    assert "first_name" in data
    assert "last_name" in data


def test_get_me_unauthenticated_401(client):
    r = client.get(f"{BASE}/me")
    assert r.status_code == 401


def test_get_me_bad_token_401(client):
    r = client.get(f"{BASE}/me", headers={"Authorization": "Bearer bad.token.xyz"})
    assert r.status_code == 401


# ── update profile ────────────────────────────────────────────────────────────

def test_update_profile_name(client, user):
    r = client.put(f"{BASE}/me", headers=user["headers"], json={"first_name": "Updated"})
    assert r.status_code == 200
    assert r.json()["first_name"] == "Updated"


def test_update_profile_email(client, user):
    new_email = f"upd_{uid()}@test.com"
    r = client.put(f"{BASE}/me", headers=user["headers"], json={"email": new_email})
    assert r.status_code == 200
    assert r.json()["email"] == new_email


def test_update_profile_unauthenticated_401(client):
    r = client.put(f"{BASE}/me", json={"first_name": "Hacker"})
    assert r.status_code == 401


# ── change password ───────────────────────────────────────────────────────────

def test_change_password_success(client, user):
    r = client.post(f"{BASE}/change-password", headers=user["headers"], json={
        "current_password": user["password"],
        "new_password": "NewPassword456!",
    })
    assert r.status_code == 200
    # old password now rejected
    r2 = client.post(f"{BASE}/login", json={"email": user["email"], "password": user["password"]})
    assert r2.status_code == 400
    # new password works
    r3 = client.post(f"{BASE}/login", json={"email": user["email"], "password": "NewPassword456!"})
    assert r3.status_code == 200


def test_change_password_wrong_current_401(client, user):
    # Wrong current password raises InvalidCredentialsException → 401
    r = client.post(f"{BASE}/change-password", headers=user["headers"], json={
        "current_password": "WrongCurrent99!",
        "new_password": "NewPassword456!",
    })
    assert r.status_code == 401


# ── refresh & logout ──────────────────────────────────────────────────────────

def test_token_refresh(client, user):
    login_r = client.post(f"{BASE}/login", json={"email": user["email"], "password": user["password"]})
    # Extract the raw cookie value and send it explicitly (httpx path-scoped cookies need this)
    refresh_cookie = login_r.cookies.get("refresh_token")
    r = client.post(f"{BASE}/refresh", cookies={"refresh_token": refresh_cookie})
    assert r.status_code == 200
    assert "access_token" in r.json()


def test_refresh_without_cookie_401(client):
    # The session-scoped client persists cookies; any earlier register/login
    # leaves a refresh_token in the jar which would make this succeed.
    client.cookies.clear()
    r = client.post(f"{BASE}/refresh")
    assert r.status_code == 401


def test_logout(client, user):
    r = client.post(f"{BASE}/logout", headers=user["headers"])
    assert r.status_code == 200
    assert "logged out" in r.json()["message"].lower()
