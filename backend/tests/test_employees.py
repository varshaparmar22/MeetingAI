"""
Employee directory endpoint tests: CRUD, role gating, CSV/Excel bulk import.
"""
import io

import openpyxl

BASE = "/api/v1/employees"


def _member_headers(client, workspace, user, other_user):
    """Invite other_user as a plain member; return their ws headers."""
    r = client.post(
        f"/api/v1/workspaces/{workspace['id']}/members",
        headers=user["headers"],
        json={"email": other_user["email"], "role": "member"},
    )
    assert r.status_code == 201, r.text
    return {**other_user["headers"], "X-Workspace-ID": workspace["id"]}


# ── CRUD ─────────────────────────────────────────────────────────────────────

def test_create_and_list_employee(client, workspace):
    r = client.post(BASE, headers=workspace["ws_headers"],
                    json={"name": "Jane Smith", "email": "Jane@Company.com", "department": "Engineering"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["name"] == "Jane Smith"
    assert body["email"] == "jane@company.com"  # lowercased
    assert body["department"] == "Engineering"

    r = client.get(BASE, headers=workspace["ws_headers"])
    assert r.status_code == 200
    emails = [e["email"] for e in r.json()]
    assert "jane@company.com" in emails


def test_duplicate_email_rejected(client, workspace):
    payload = {"name": "Jane", "email": "dup@company.com"}
    assert client.post(BASE, headers=workspace["ws_headers"], json=payload).status_code == 201
    r = client.post(BASE, headers=workspace["ws_headers"], json=payload)
    assert r.status_code == 400
    assert "already exists" in r.json()["detail"]


def test_invalid_email_rejected(client, workspace):
    r = client.post(BASE, headers=workspace["ws_headers"],
                    json={"name": "Bad", "email": "not-an-email"})
    assert r.status_code == 422


def test_delete_employee(client, workspace):
    r = client.post(BASE, headers=workspace["ws_headers"],
                    json={"name": "Temp", "email": "temp@company.com"})
    emp_id = r.json()["id"]

    assert client.delete(f"{BASE}/{emp_id}", headers=workspace["ws_headers"]).status_code == 204
    emails = [e["email"] for e in client.get(BASE, headers=workspace["ws_headers"]).json()]
    assert "temp@company.com" not in emails


def test_delete_unknown_employee_404(client, workspace):
    import uuid
    r = client.delete(f"{BASE}/{uuid.uuid4()}", headers=workspace["ws_headers"])
    assert r.status_code == 404


# ── Role gating ──────────────────────────────────────────────────────────────

def test_member_can_read_but_not_write(client, workspace, user, other_user):
    member_headers = _member_headers(client, workspace, user, other_user)

    assert client.get(BASE, headers=member_headers).status_code == 200

    r = client.post(BASE, headers=member_headers, json={"name": "X", "email": "x@company.com"})
    assert r.status_code == 403

    # seed one as owner so there's something to delete
    emp = client.post(BASE, headers=workspace["ws_headers"],
                      json={"name": "Y", "email": "y@company.com"}).json()
    assert client.delete(f"{BASE}/{emp['id']}", headers=member_headers).status_code == 403


def test_non_member_denied(client, workspace, other_user):
    headers = {**other_user["headers"], "X-Workspace-ID": workspace["id"]}
    assert client.get(BASE, headers=headers).status_code == 403


# ── Bulk import ──────────────────────────────────────────────────────────────

def _import(client, headers, filename, content, content_type="text/csv"):
    return client.post(f"{BASE}/import", headers=headers,
                       files={"file": (filename, content, content_type)})


def test_import_csv_happy_path(client, workspace):
    csv_bytes = b"name,email,department\nAlice Kim,alice@corp.com,Design\nBob Lee,bob@corp.com,\n"
    r = _import(client, workspace["ws_headers"], "team.csv", csv_bytes)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["imported"] == 2
    assert body["skipped"] == 0
    assert body["errors"] == []

    emails = {e["email"] for e in client.get(BASE, headers=workspace["ws_headers"]).json()}
    assert {"alice@corp.com", "bob@corp.com"} <= emails


def test_import_csv_bad_header(client, workspace):
    r = _import(client, workspace["ws_headers"], "bad.csv", b"fullname,mail\nA,B\n")
    assert r.status_code == 400
    assert "header" in r.json()["detail"].lower()


def test_import_csv_invalid_rows_reported(client, workspace):
    csv_bytes = b"name,email\nGood One,good@corp.com\n,missing-name@corp.com\nBad Email,not-an-email\n"
    r = _import(client, workspace["ws_headers"], "mixed.csv", csv_bytes)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["imported"] == 1
    assert len(body["errors"]) == 2
    assert {e["row"] for e in body["errors"]} == {3, 4}


def test_import_skips_duplicates(client, workspace):
    client.post(BASE, headers=workspace["ws_headers"],
                json={"name": "Existing", "email": "existing@corp.com"})
    csv_bytes = b"name,email\nExisting,existing@corp.com\nTwin,twin@corp.com\nTwin Again,twin@corp.com\n"
    r = _import(client, workspace["ws_headers"], "dups.csv", csv_bytes)
    body = r.json()
    assert body["imported"] == 1   # only twin@corp.com (first occurrence)
    assert body["skipped"] == 2    # existing + in-file duplicate


def test_import_rejects_txt(client, workspace):
    r = _import(client, workspace["ws_headers"], "notes.txt", b"name,email\nA,a@b.com\n", "text/plain")
    assert r.status_code == 400
    assert "csv" in r.json()["detail"].lower()


def test_import_xlsx(client, workspace):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Name", "Email", "Department"])
    ws.append(["Xena Ray", "xena@corp.com", "Ops"])
    ws.append(["Yuri Oda", "yuri@corp.com", None])
    buf = io.BytesIO()
    wb.save(buf)

    r = _import(client, workspace["ws_headers"], "team.xlsx", buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["imported"] == 2
    assert body["errors"] == []


def test_import_requires_manager(client, workspace, user, other_user):
    member_headers = _member_headers(client, workspace, user, other_user)
    r = _import(client, member_headers, "team.csv", b"name,email\nA,a@corp.com\n")
    assert r.status_code == 403
