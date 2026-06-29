"""Tests for /api/v1/workspaces/* endpoints — CRUD + member management + auth rules."""
from tests.conftest import uid

BASE = "/api/v1/workspaces"


# ── create ────────────────────────────────────────────────────────────────────

def test_create_workspace(client, user):
    r = client.post(BASE, headers=user["headers"],
                    json={"name": "Acme", "slug": f"acme-{uid()}"})
    assert r.status_code == 201
    data = r.json()
    assert data["name"] == "Acme"
    assert "id" in data
    assert "slug" in data


def test_create_workspace_requires_auth(client):
    r = client.post(BASE, json={"name": "X", "slug": f"x-{uid()}"})
    assert r.status_code == 401


def test_create_workspace_missing_slug_422(client, user):
    r = client.post(BASE, headers=user["headers"], json={"name": "No Slug"})
    assert r.status_code == 422


def test_create_workspace_missing_name_422(client, user):
    r = client.post(BASE, headers=user["headers"], json={"slug": f"no-name-{uid()}"})
    assert r.status_code == 422


def test_create_workspace_duplicate_slug_400(client, user):
    slug = f"dup-{uid()}"
    client.post(BASE, headers=user["headers"], json={"name": "First", "slug": slug})
    r = client.post(BASE, headers=user["headers"], json={"name": "Second", "slug": slug})
    assert r.status_code == 400


# ── list ──────────────────────────────────────────────────────────────────────

def test_list_workspaces(client, user):
    slug = f"ls-{uid()}"
    client.post(BASE, headers=user["headers"], json={"name": "Listed", "slug": slug})
    r = client.get(BASE, headers=user["headers"])
    assert r.status_code == 200
    ids = [w["id"] for w in r.json()]
    # find the workspace we just created by slug
    r2 = client.post(BASE, headers=user["headers"], json={"name": "Also", "slug": f"also-{uid()}"})
    assert r2.json()["id"] in [w["id"] for w in client.get(BASE, headers=user["headers"]).json()]


def test_list_workspaces_creator_is_owner(client, user):
    slug = f"own-{uid()}"
    r = client.post(BASE, headers=user["headers"], json={"name": "Own", "slug": slug})
    ws_id = r.json()["id"]
    workspaces = client.get(BASE, headers=user["headers"]).json()
    match = next((w for w in workspaces if w["id"] == ws_id), None)
    assert match is not None
    assert match["role"] == "owner"


def test_list_workspaces_requires_auth(client):
    r = client.get(BASE)
    assert r.status_code == 401


# ── get ───────────────────────────────────────────────────────────────────────

def test_get_workspace(client, workspace, user):
    r = client.get(f"{BASE}/{workspace['id']}", headers=user["headers"])
    assert r.status_code == 200
    assert r.json()["id"] == workspace["id"]


def test_get_workspace_not_member_403(client, workspace, other_user):
    r = client.get(f"{BASE}/{workspace['id']}", headers=other_user["headers"])
    assert r.status_code == 403


def test_get_workspace_unknown_id_403(client, user):
    import uuid
    r = client.get(f"{BASE}/{uuid.uuid4()}", headers=user["headers"])
    assert r.status_code == 403  # not a member → forbidden (not 404)


# ── update ────────────────────────────────────────────────────────────────────

def test_update_workspace_as_owner(client, workspace, user):
    r = client.put(f"{BASE}/{workspace['id']}", headers=user["headers"],
                   json={"name": "Renamed"})
    assert r.status_code == 200
    assert r.json()["name"] == "Renamed"


def test_update_workspace_as_member_403(client, workspace, user, other_user):
    # add other_user as member
    client.post(f"{BASE}/{workspace['id']}/members", headers=user["headers"],
                json={"email": other_user["email"], "role": "member"})
    r = client.put(f"{BASE}/{workspace['id']}", headers=other_user["headers"],
                   json={"name": "Hijack"})
    assert r.status_code == 403


def test_update_workspace_unauthenticated_401(client, workspace):
    r = client.put(f"{BASE}/{workspace['id']}", json={"name": "Hijack"})
    assert r.status_code == 401


# ── delete ────────────────────────────────────────────────────────────────────

def test_delete_workspace(client, user):
    slug = f"del-{uid()}"
    r = client.post(BASE, headers=user["headers"], json={"name": "ToDelete", "slug": slug})
    ws_id = r.json()["id"]
    r = client.delete(f"{BASE}/{ws_id}", headers=user["headers"])
    assert r.status_code == 204


def test_get_deleted_workspace_404(client, user):
    slug = f"del2-{uid()}"
    r = client.post(BASE, headers=user["headers"], json={"name": "Gone", "slug": slug})
    ws_id = r.json()["id"]
    client.delete(f"{BASE}/{ws_id}", headers=user["headers"])
    r = client.get(f"{BASE}/{ws_id}", headers=user["headers"])
    assert r.status_code == 404


def test_delete_workspace_as_member_403(client, workspace, user, other_user):
    client.post(f"{BASE}/{workspace['id']}/members", headers=user["headers"],
                json={"email": other_user["email"], "role": "member"})
    r = client.delete(f"{BASE}/{workspace['id']}", headers=other_user["headers"])
    assert r.status_code == 403


# ── members ───────────────────────────────────────────────────────────────────

def test_add_member(client, workspace, user, other_user):
    r = client.post(f"{BASE}/{workspace['id']}/members", headers=user["headers"],
                    json={"email": other_user["email"], "role": "member"})
    assert r.status_code == 201
    assert r.json()["email"] == other_user["email"]
    assert r.json()["role"] == "member"


def test_list_members_count(client, workspace, user, other_user):
    client.post(f"{BASE}/{workspace['id']}/members", headers=user["headers"],
                json={"email": other_user["email"], "role": "member"})
    r = client.get(f"{BASE}/{workspace['id']}/members", headers=user["headers"])
    assert r.status_code == 200
    assert len(r.json()) == 2  # owner + new member


def test_member_can_view_workspace(client, workspace, user, other_user):
    client.post(f"{BASE}/{workspace['id']}/members", headers=user["headers"],
                json={"email": other_user["email"], "role": "member"})
    r = client.get(f"{BASE}/{workspace['id']}", headers=other_user["headers"])
    assert r.status_code == 200


def test_member_cannot_edit_workspace(client, workspace, user, other_user):
    client.post(f"{BASE}/{workspace['id']}/members", headers=user["headers"],
                json={"email": other_user["email"], "role": "member"})
    r = client.put(f"{BASE}/{workspace['id']}", headers=other_user["headers"],
                   json={"name": "Hijack"})
    assert r.status_code == 403


def test_promote_member_to_admin(client, workspace, user, other_user):
    add_r = client.post(f"{BASE}/{workspace['id']}/members", headers=user["headers"],
                        json={"email": other_user["email"], "role": "member"})
    target_id = add_r.json()["user_id"]
    r = client.put(f"{BASE}/{workspace['id']}/members/{target_id}", headers=user["headers"],
                   json={"role": "admin"})
    assert r.status_code == 200
    assert r.json()["role"] == "admin"


def test_admin_can_edit_workspace(client, workspace, user, other_user):
    add_r = client.post(f"{BASE}/{workspace['id']}/members", headers=user["headers"],
                        json={"email": other_user["email"], "role": "admin"})
    r = client.put(f"{BASE}/{workspace['id']}", headers=other_user["headers"],
                   json={"name": "Admin Edit"})
    assert r.status_code == 200


def test_admin_cannot_grant_owner_role(client, workspace, user, other_user):
    add_r = client.post(f"{BASE}/{workspace['id']}/members", headers=user["headers"],
                        json={"email": other_user["email"], "role": "admin"})
    target_id = add_r.json()["user_id"]
    r = client.put(f"{BASE}/{workspace['id']}/members/{target_id}",
                   headers=other_user["headers"], json={"role": "owner"})
    assert r.status_code == 403


def test_last_owner_cannot_be_removed(client, workspace, user):
    owner_id = user["id"]
    r = client.delete(f"{BASE}/{workspace['id']}/members/{owner_id}",
                      headers=user["headers"])
    assert r.status_code == 400


def test_remove_member(client, workspace, user, other_user):
    add_r = client.post(f"{BASE}/{workspace['id']}/members", headers=user["headers"],
                        json={"email": other_user["email"], "role": "member"})
    target_id = add_r.json()["user_id"]
    r = client.delete(f"{BASE}/{workspace['id']}/members/{target_id}",
                      headers=user["headers"])
    assert r.status_code == 204
    # member list back to 1
    members = client.get(f"{BASE}/{workspace['id']}/members", headers=user["headers"]).json()
    assert len(members) == 1
