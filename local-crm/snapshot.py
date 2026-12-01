"""READ-ONLY snapshot of the CRM (GET requests only) -> local-crm/snapshot.json.

Usage (PowerShell):
  $env:CRM_BASE="https://.../api/v1"; $env:CRM_TOKEN="<token>"; py local-crm/snapshot.py
"""
import datetime
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ownership_sync import config  # noqa: E402
from ownership_sync.crm import Crm  # noqa: E402

if config.IS_LOCAL_CRM:
    sys.exit("Set CRM_BASE/CRM_TOKEN to the REAL CRM first (refusing to snapshot the mock).")
crm = Crm()
accounts = [a for a in crm.list_accounts() if not a.get("created_by_candidate")]
contacts, page = [], 1
while True:
    j = crm._req("GET", "/contacts", params={"page": page, "page_size": 100})
    contacts += j["data"]
    if len(contacts) >= j["total"] or not j["data"]:
        break
    page += 1
out = Path(__file__).with_name("snapshot.json")
out.write_text(json.dumps({"taken_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                           "accounts": accounts, "contacts": contacts}, indent=1))
print(f"accounts={len(accounts)} contacts={len(contacts)} -> {out}")
