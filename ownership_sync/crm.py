"""Thin CRM API client. The only module that talks HTTP to the CRM."""
import requests

from . import config


class CrmError(Exception):
    def __init__(self, status, detail):
        super().__init__(f"CRM {status}: {detail}")
        self.status, self.detail = status, detail


class Crm:
    def __init__(self, base=None, token=None):
        self.base = (base or config.CRM_BASE).rstrip("/")
        self.s = requests.Session()
        self.s.headers["Authorization"] = f"Bearer {token or config.CRM_TOKEN}"

    def _req(self, method, path, **kw):
        r = self.s.request(method, self.base + path, timeout=30, **kw)
        if not r.ok:
            try:
                detail = r.json().get("detail", r.text)
            except ValueError:
                detail = r.text
            raise CrmError(r.status_code, detail)
        return r.json()

    def list_accounts(self, **filters):
        out, page = [], 1
        while True:
            j = self._req("GET", "/accounts", params={**filters, "page": page, "page_size": 100})
            out += j["data"]
            if len(out) >= j["total"] or not j["data"]:
                return out
            page += 1

    def list_contacts(self, **filters):
        out, page = [], 1
        while True:
            j = self._req("GET", "/contacts", params={**filters, "page": page, "page_size": 100})
            out += j["data"]
            if len(out) >= j["total"] or not j["data"]:
                return out
            page += 1

    def get_account(self, account_id):
        return self._req("GET", f"/accounts/{account_id}")

    def create_account(self, fields) -> str:
        return self._req("POST", "/accounts", json=fields)["account_id"]

    def patch_account(self, account_id, fields):
        return self._req("PATCH", f"/accounts/{account_id}", json=fields)
