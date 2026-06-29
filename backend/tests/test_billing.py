"""Tests for /api/v1/billing/* endpoints."""
import uuid as _uuid
from tests.conftest import minimal_wav, uid

BASE = "/api/v1/billing"


def _ws_headers(user, workspace):
    return {**user["headers"], "X-Workspace-ID": workspace["id"]}


# ── plans (public) ────────────────────────────────────────────────────────────

def test_list_plans_public(client):
    r = client.get(f"{BASE}/plans")
    assert r.status_code == 200


def test_list_plans_has_four_tiers(client):
    data = client.get(f"{BASE}/plans").json()
    plan_ids = {p["id"] for p in data["plans"]}
    assert {"free", "pro", "business", "enterprise"} == plan_ids


def test_list_plans_free_price_is_zero(client):
    plans = client.get(f"{BASE}/plans").json()["plans"]
    free = next(p for p in plans if p["id"] == "free")
    assert free["price"] == 0


def test_list_plans_has_currency(client):
    data = client.get(f"{BASE}/plans").json()
    assert "currency" in data
    assert data["currency"] in ("usd", "inr")


def test_list_plans_shape(client):
    plans = client.get(f"{BASE}/plans").json()["plans"]
    for p in plans:
        assert "id" in p
        assert "name" in p
        assert "price" in p
        assert "meetings_per_month" in p
        assert "max_members" in p
        assert "storage_mb" in p


# ── subscription (workspace-level) ───────────────────────────────────────────

def test_subscription_defaults_to_free(client, workspace, user):
    r = client.get(f"{BASE}/subscription", headers=_ws_headers(user, workspace))
    assert r.status_code == 200
    assert r.json()["plan"] == "free"
    assert r.json()["status"] == "active"


def test_subscription_overview_shape(client, workspace, user):
    data = client.get(f"{BASE}/subscription", headers=_ws_headers(user, workspace)).json()
    for field in ("plan", "status", "limits", "usage"):
        assert field in data, f"missing field: {field}"


def test_subscription_usage_metrics(client, workspace, user):
    usage = client.get(f"{BASE}/subscription",
                       headers=_ws_headers(user, workspace)).json()["usage"]
    assert "meetings_this_month" in usage
    assert "storage_mb" in usage
    assert "members" in usage
    # brand-new workspace: 1 member (the owner), 0 meetings
    assert usage["members"] == 1
    assert usage["meetings_this_month"] == 0


def test_subscription_requires_auth(client, workspace):
    r = client.get(f"{BASE}/subscription",
                   headers={"X-Workspace-ID": workspace["id"]})
    assert r.status_code == 401


def test_subscription_requires_workspace_header(client, user):
    r = client.get(f"{BASE}/subscription", headers=user["headers"])
    assert r.status_code == 422


# ── upload 402 enforcement ────────────────────────────────────────────────────

def test_upload_enforces_free_plan_meeting_limit(client, user):
    """6th upload on a Free workspace (limit=5) must return 402."""
    from app.infrastructure.database import SessionLocal
    from app.infrastructure.models import Meeting

    # Fresh workspace for this test
    ws = client.post("/api/v1/workspaces", headers=user["headers"],
                     json={"name": "LimitWS", "slug": f"limit-{uid()}"}).json()
    ws_headers = {**user["headers"], "X-Workspace-ID": ws["id"]}

    # Insert 5 meetings directly so we hit the limit without running Whisper 5×
    db = SessionLocal()
    try:
        for i in range(5):
            db.add(Meeting(
                id=_uuid.uuid4(),
                workspace_id=_uuid.UUID(ws["id"]),
                title=f"Filler {i}",
                original_filename=f"filler_{i}.wav",
            ))
        db.commit()
    finally:
        db.close()

    # 6th upload via the API must be blocked
    r = client.post(
        "/api/v1/meetings/upload",
        headers=ws_headers,
        files={"file": ("over.wav", minimal_wav(), "audio/wav")},
    )
    assert r.status_code == 402


# ── checkout ──────────────────────────────────────────────────────────────────

def test_checkout_invalid_plan_400(client, workspace, user):
    r = client.post(f"{BASE}/checkout", headers=_ws_headers(user, workspace),
                    json={"plan": "platinum"})
    assert r.status_code == 400


def test_checkout_free_plan_rejected_400(client, workspace, user):
    r = client.post(f"{BASE}/checkout", headers=_ws_headers(user, workspace),
                    json={"plan": "free"})
    assert r.status_code == 400


def test_checkout_pro_plan(client, workspace, user):
    """Pro plan checkout returns 200 with a URL (Stripe configured) or 503 (unconfigured)."""
    r = client.post(f"{BASE}/checkout", headers=_ws_headers(user, workspace),
                    json={"plan": "pro"})
    assert r.status_code in (200, 503)
    if r.status_code == 200:
        assert "url" in r.json()


# ── portal ────────────────────────────────────────────────────────────────────

def test_portal_stripe_not_configured_503(client, workspace, user):
    """Without real Stripe keys the portal endpoint must degrade to 503."""
    r = client.post(f"{BASE}/portal", headers=_ws_headers(user, workspace))
    assert r.status_code in (400, 503)  # 400 if no customer_id yet, 503 if unconfigured
