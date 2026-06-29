"""Runtime smoke test for Sprint 3 endpoints (auth profile/password + workspace/member mgmt).
Runs in-process via FastAPI TestClient against the configured Postgres DB.
"""
import sys
import time
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
S = str(int(time.time()))
A_EMAIL = f"owner_{S}@example.com"
B_EMAIL = f"member_{S}@example.com"
PWD = "Password123!"
NEW_PWD = "NewPassword456!"

passes, fails = 0, 0

def check(label, cond, detail=""):
    global passes, fails
    if cond:
        passes += 1
        print(f"[PASS] {label}")
    else:
        fails += 1
        print(f"[FAIL] {label} :: {detail}")

def auth(token):
    return {"Authorization": f"Bearer {token}"}

# 1. Register A + B (register must auto-login: return access_token + user)
r = client.post("/api/v1/auth/register", json={"email": A_EMAIL, "password": PWD, "first_name": "Ada", "last_name": "Owner"})
check("register A -> 201", r.status_code == 201, r.text)
check("register A returns access_token", bool(r.json().get("access_token")), r.text)
check("register A returns user", r.json().get("user", {}).get("email") == A_EMAIL, r.text)
check("register A sets refresh cookie", "refresh_token" in r.cookies, str(dict(r.cookies)))
r = client.post("/api/v1/auth/register", json={"email": B_EMAIL, "password": PWD, "first_name": "Ben", "last_name": "Member"})
check("register B -> 201", r.status_code == 201, r.text)

# 2. Login A
r = client.post("/api/v1/auth/login", json={"email": A_EMAIL, "password": PWD})
check("login A -> 200", r.status_code == 200, r.text)
a_token = r.json().get("access_token", "")
check("login A returns token", bool(a_token))

# 3. Update profile A
r = client.put("/api/v1/auth/me", headers=auth(a_token), json={"first_name": "Adelaide"})
check("PUT /auth/me -> 200", r.status_code == 200, r.text)
check("profile name updated", r.json().get("first_name") == "Adelaide", r.text)

# 4. Create workspace
r = client.post("/api/v1/workspaces", headers=auth(a_token), json={"name": "Acme", "slug": f"acme-{S}"})
check("create workspace -> 201", r.status_code == 201, r.text)
ws_id = r.json().get("id")

# 5. List / get / rename
r = client.get("/api/v1/workspaces", headers=auth(a_token))
check("list workspaces contains new ws as owner",
      any(w["id"] == ws_id and w["role"] == "owner" for w in r.json()), r.text)
r = client.get(f"/api/v1/workspaces/{ws_id}", headers=auth(a_token))
check("GET /workspaces/{id} -> 200", r.status_code == 200, r.text)
r = client.put(f"/api/v1/workspaces/{ws_id}", headers=auth(a_token), json={"name": "Acme Corp"})
check("PUT /workspaces/{id} rename -> 200", r.status_code == 200 and r.json()["name"] == "Acme Corp", r.text)

# 6. Login B; B is not a member -> 403
r = client.post("/api/v1/auth/login", json={"email": B_EMAIL, "password": PWD})
b_token = r.json().get("access_token", "")
r = client.get(f"/api/v1/workspaces/{ws_id}", headers=auth(b_token))
check("B (non-member) GET ws -> 403", r.status_code == 403, r.text)

# 7. Add B as member
r = client.post(f"/api/v1/workspaces/{ws_id}/members", headers=auth(a_token), json={"email": B_EMAIL, "role": "member"})
check("add member B -> 201", r.status_code == 201, r.text)
b_user_id = r.json().get("user_id")

# 8. Members list shows 2
r = client.get(f"/api/v1/workspaces/{ws_id}/members", headers=auth(a_token))
check("list members -> 2 members", r.status_code == 200 and len(r.json()) == 2, r.text)

# 9. B can now view
r = client.get(f"/api/v1/workspaces/{ws_id}", headers=auth(b_token))
check("B (member) GET ws -> 200", r.status_code == 200, r.text)

# 10. B (member) cannot rename -> 403
r = client.put(f"/api/v1/workspaces/{ws_id}", headers=auth(b_token), json={"name": "Hijack"})
check("B (member) rename -> 403", r.status_code == 403, r.text)

# 11. Promote B to admin
r = client.put(f"/api/v1/workspaces/{ws_id}/members/{b_user_id}", headers=auth(a_token), json={"role": "admin"})
check("promote B to admin -> 200", r.status_code == 200 and r.json()["role"] == "admin", r.text)

# 12. B (admin) can rename
r = client.put(f"/api/v1/workspaces/{ws_id}", headers=auth(b_token), json={"name": "Acme Inc"})
check("B (admin) rename -> 200", r.status_code == 200, r.text)

# 13. B (admin) cannot grant owner (only owner can)
r = client.put(f"/api/v1/workspaces/{ws_id}/members/{b_user_id}", headers=auth(b_token), json={"role": "owner"})
check("B (admin) self-promote to owner -> 403", r.status_code == 403, r.text)

# 14. Last-owner protection: A removes self (only owner) -> 400
a_user_id = client.get("/api/v1/auth/me", headers=auth(a_token)).json()["id"]
r = client.delete(f"/api/v1/workspaces/{ws_id}/members/{a_user_id}", headers=auth(a_token))
check("remove last owner -> 400", r.status_code == 400, r.text)

# 15. Remove B
r = client.delete(f"/api/v1/workspaces/{ws_id}/members/{b_user_id}", headers=auth(a_token))
check("remove member B -> 204", r.status_code == 204, r.text)

# 16. Change password A, re-login with new password
r = client.post("/api/v1/auth/change-password", headers=auth(a_token), json={"current_password": PWD, "new_password": NEW_PWD})
check("change-password -> 200", r.status_code == 200, r.text)
r = client.post("/api/v1/auth/login", json={"email": A_EMAIL, "password": NEW_PWD})
check("login with new password -> 200", r.status_code == 200, r.text)
r = client.post("/api/v1/auth/login", json={"email": A_EMAIL, "password": PWD})
check("login with old password -> 400", r.status_code == 400, r.text)

# 17. Delete workspace, then 404
r = client.delete(f"/api/v1/workspaces/{ws_id}", headers=auth(a_token))
check("delete workspace -> 204", r.status_code == 204, r.text)
r = client.get(f"/api/v1/workspaces/{ws_id}", headers=auth(a_token))
check("GET deleted ws -> 404", r.status_code == 404, r.text)

print(f"\n==== RESULT: {passes} passed, {fails} failed ====")
sys.exit(1 if fails else 0)
