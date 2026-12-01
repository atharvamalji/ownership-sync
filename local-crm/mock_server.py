"""Local mock of the CRM API, built from snapshot.json. In-memory; POST /__reset restores the snapshot.
Mirrors behaviour observed on the real API.  Run:  py local-crm/mock_server.py   (port 4010)
"""
import copy
import datetime
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PORT = int(os.environ.get("PORT", 4010))
TOKEN = os.environ.get("MOCK_TOKEN", "local-test-token")
SNAP = json.loads((Path(__file__).parent / "snapshot.json").read_text())
STATUSES = ["Active", "Inactive", "Needs Review"]
MUTABLE = ["name", "parent_id", "status", "note", "care_type", "phone", "billing_street", "billing_city",
           "billing_state", "billing_zip", "chow_current_account", "duplicate_of_account"]
S = {}


def reset():
    S["accounts"] = {a["account_id"]: copy.deepcopy(a) for a in SNAP["accounts"]}
    S["contacts"] = copy.deepcopy(SNAP["contacts"])
    S["seq"] = 0


reset()


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")


def paginate(rows, q):
    p, ps = int(q.get("page", [1])[0]), min(int(q.get("page_size", [25])[0]), 100)
    return {"data": rows[(p - 1) * ps: p * ps], "page": p, "page_size": ps, "total": len(rows)}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return None

    def route(self, method):
        u = urlparse(self.path)
        q, p = parse_qs(u.query), u.path.rstrip("/")
        if p == "/__reset" and method == "POST":
            reset()
            return self.send(200, {"message": "reset"})
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            return self.send(401, {"detail": "Provide your candidate token as: Authorization: Bearer <token>"})
        A = S["accounts"]

        def pname(i):
            return A[i]["name"] if i in A else ""

        if p == "/api/v1/me":
            return self.send(200, {"candidate": "local", "message": "Token OK (mock)"})
        if p == "/api/v1/accounts" and method == "GET":
            rows = list(A.values())

            def g(k):
                return (q.get(k) or [""])[0].lower()

            if g("q"):
                rows = [a for a in rows if g("q") in " ".join([a["name"], a["billing_city"], a["billing_street"]]).lower()]
            if g("city"):
                rows = [a for a in rows if a["billing_city"].lower() == g("city")]
            if g("state"):
                rows = [a for a in rows if a["billing_state"].lower() == g("state")]
            if g("zip"):
                rows = [a for a in rows if a["billing_zip"] == g("zip")]
            if g("street"):
                rows = [a for a in rows if g("street") in a["billing_street"].lower()]
            if "parent_id" in q:
                rows = [a for a in rows if a["parent_id"] == q["parent_id"][0]]
            return self.send(200, paginate(sorted(rows, key=lambda a: a["name"]), q))
        if p == "/api/v1/accounts" and method == "POST":
            b = self.body()
            if not b or not b.get("name"):
                return self.send(422, {"detail": "name is required"})
            if b.get("parent_id") and b["parent_id"] not in A:
                return self.send(422, {"detail": "parent_id does not exist"})
            S["seq"] += 1
            i = f"001MOCK{S['seq']:011d}"
            A[i] = {"account_id": i, "name": b["name"], "parent_id": b.get("parent_id", ""),
                    "parent_name": pname(b.get("parent_id", "")),
                    "billing_street": b.get("billing_street", ""), "billing_city": b.get("billing_city", ""),
                    "billing_state": b.get("billing_state", ""), "billing_zip": b.get("billing_zip", ""),
                    "care_type": b.get("care_type", ""),
                    "status": b["status"] if b.get("status") in STATUSES else "Active",
                    "phone": b.get("phone", ""), "lifetime_revenue": 0, "outstanding_ar": 0,
                    "chow_current_account": "", "duplicate_of_account": "", "note": b.get("note", ""),
                    "created_by_candidate": True, "updated_at": now()}
            return self.send(201, {"account_id": i, "message": "created"})
        m = re.fullmatch(r"/api/v1/accounts/([^/]+)", p)
        if m:
            a = A.get(m[1])
            if method == "GET":
                return self.send(200, a) if a else self.send(404, {"detail": "Account not found"})
            if method == "PATCH":
                if not a:
                    return self.send(404, {"detail": "Account not found"})
                b = self.body() or {}
                keys = [k for k in MUTABLE if k in b]
                if not keys:
                    return self.send(422, {"detail": f"No mutable fields provided. Mutable: {MUTABLE}"})
                if "status" in b and b["status"] not in STATUSES:
                    return self.send(422, {"detail": f"status must be one of {STATUSES}"})
                if b.get("parent_id") and b["parent_id"] not in A:
                    return self.send(422, {"detail": "parent_id does not exist"})
                for k in ("chow_current_account", "duplicate_of_account"):
                    if b.get(k) and b[k] not in A:
                        return self.send(422, {"detail": f"{k} must reference an existing account_id"})
                for k in keys:
                    a[k] = b[k]
                fields = set(keys)
                if "parent_id" in b:
                    a["parent_name"] = pname(b["parent_id"])
                    fields.add("parent_name")
                a["updated_at"] = now()
                return self.send(200, {"account_id": a["account_id"], "message": "updated", "fields": sorted(fields)})
            return self.send(405, {"detail": "Method Not Allowed"})
        if p == "/api/v1/contacts" and method == "GET":
            rows = S["contacts"]
            if "account_id" in q:
                rows = [c for c in rows if c.get("account_id") == q["account_id"][0]]
            return self.send(200, paginate(rows, q))
        self.send(404, {"detail": "Not Found"})

    def do_GET(self): self.route("GET")
    def do_POST(self): self.route("POST")
    def do_PATCH(self): self.route("PATCH")
    def do_DELETE(self): self.route("DELETE")


if __name__ == "__main__":
    print(f"mock CRM on http://127.0.0.1:{PORT}/api/v1  token={TOKEN}  ({len(S['accounts'])} accounts)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
