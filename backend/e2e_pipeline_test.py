"""
End-to-end pipeline test against the LIVE backend (http://127.0.0.1:8000).

Exercises: register -> create workspace -> upload audio -> poll job-status
-> fetch transcript + summary. Uses local storage + local Whisper + Claude.
Run: ./venv/Scripts/python.exe e2e_pipeline_test.py
"""

import sys
import time
import uuid

import httpx

BASE = "http://127.0.0.1:8000/api/v1"
WAV = "sample_meeting.wav"


def main() -> int:
    email = f"e2e_{uuid.uuid4().hex[:8]}@example.com"
    password = "TestPass123!"

    with httpx.Client(timeout=120.0, follow_redirects=True) as c:
        # 1. Register (auto-login -> returns access_token)
        r = c.post(f"{BASE}/auth/register", json={
            "email": email, "password": password,
            "first_name": "E2E", "last_name": "Tester",
        })
        print("register:", r.status_code)
        r.raise_for_status()
        token = r.json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}

        # 2. Create workspace
        slug = f"e2e-{uuid.uuid4().hex[:8]}"
        r = c.post(f"{BASE}/workspaces", json={"name": "E2E WS", "slug": slug}, headers=auth)
        print("create workspace:", r.status_code)
        r.raise_for_status()
        body = r.json()
        ws = body.get("data", body)
        ws_id = ws["id"]
        print("workspace id:", ws_id)
        wsh = {**auth, "X-Workspace-ID": ws_id}

        # 3. Upload audio
        with open(WAV, "rb") as f:
            r = c.post(
                f"{BASE}/meetings/upload",
                headers=wsh,
                files={"file": (WAV, f, "audio/wav")},
                data={"title": "E2E Product Sync"},
            )
        print("upload:", r.status_code)
        r.raise_for_status()
        meeting = r.json()
        mid = meeting["id"]
        print("meeting id:", mid, "| status:", meeting["status"], "| s3_url:", meeting.get("s3_url"))

        # 4. Poll job-status
        final = None
        for i in range(120):  # up to ~120s
            r = c.get(f"{BASE}/meetings/{mid}/job-status", headers=wsh)
            js = r.json()
            st = js.get("status")
            print(f"  poll {i:>3}: status={st} has_transcript={js.get('has_transcript')} has_summary={js.get('has_summary')}")
            if st in ("completed", "failed"):
                final = st
                break
            time.sleep(2)

        if final != "completed":
            print(f"\nPIPELINE DID NOT COMPLETE (final status={final})")
            # Still try to read detail for diagnostics
            d = c.get(f"{BASE}/meetings/{mid}", headers=wsh).json()
            print("meeting detail:", d)
            return 1

        # 5. Fetch transcript + summary
        tr = c.get(f"{BASE}/meetings/{mid}/transcript", headers=wsh).json()
        su = c.get(f"{BASE}/meetings/{mid}/summary", headers=wsh).json()

        print("\n===== TRANSCRIPT =====")
        print(tr.get("transcript", "").strip())
        print("\n===== SUMMARY =====")
        print(su.get("summary"))
        print("\n----- action items -----")
        for a in su.get("action_items", []):
            print(" -", a)
        print("\n----- key topics -----")
        print(su.get("key_topics"))

        ok = bool(tr.get("transcript")) and bool(su.get("summary"))
        print("\nRESULT:", "PASS" if ok else "FAIL")
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
