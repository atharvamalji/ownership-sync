"""The ONLY module that writes to the CRM, and only for proposals a human approved.

Before writing, every guard is re-checked against the LIVE CRM (nothing is trusted from proposal time):
  expect         fields still have the values we saw (someone else may have changed the account)
  sop            billing SOP re-evaluated on fresh revenue/AR: 'direct' needs NOT(rev>0 and AR>0), 'chow' needs both
  not_self       an account can never be its own duplicate/CHOW target (the API itself would allow it)
  no_account_at  creating would not duplicate an account already at that address under the target parent
A failed guard -> status 'blocked' (nothing written). An API error mid-way -> 'failed' with progress saved
(e.g. the id of an already-created account) so a retry resumes instead of creating a second account.
"""
import datetime

from .crm import CrmError
from .normalize import street_key, zip5


class Blocked(Exception):
    pass


def _check_guards(guards, crm):
    for g in guards:
        t = g["type"]
        if t == "expect":
            a = crm.get_account(g["account_id"])
            for k, v in g["values"].items():
                if a.get(k) != v:
                    raise Blocked(f"{g['account_id']}.{k} is now {a.get(k)!r}, expected {v!r} - CRM changed since the proposal; re-run sync.")
        elif t == "sop":
            a = crm.get_account(g["account_id"])
            both = (a["lifetime_revenue"] or 0) > 0 and (a["outstanding_ar"] or 0) > 0
            if g["mode"] == "direct" and both:
                raise Blocked("SOP: account now has revenue AND outstanding AR - it must not be re-parented; re-run sync (will propose CHOW).")
            if g["mode"] == "chow" and not both:
                raise Blocked("SOP: account no longer has both revenue and AR - CHOW not required; re-run sync.")
        elif t == "not_self":
            if g["a"] == g["b"]:
                raise Blocked("Refusing to link an account to itself.")
        elif t == "no_account_at":
            for a in crm.list_accounts(zip=g["zip"]):
                if street_key(a["billing_street"]) == street_key(g["street"]) and zip5(a["billing_zip"]) == zip5(g["zip"]) \
                        and a["parent_id"] == g["parent_id"]:
                    raise Blocked(f"An account already exists at this address under the target parent: {a['account_id']} '{a['name']}'.")


def _resolve(fields, ids):
    """Fill `$new_id` placeholders (ids created earlier in the same proposal) and `{today}` (date of the actual write)."""
    out = {}
    for k, v in fields.items():
        if isinstance(v, str):
            v = ids.get(v[1:], v) if v.startswith("$") else v
            if isinstance(v, str):
                v = v.replace("{today}", datetime.date.today().isoformat())
        out[k] = v
    return out


def apply(proposal, crm, store):
    """Execute an approved proposal. Returns (status, result). Persists progress and the final outcome."""
    key = proposal["key"]
    progress = proposal.get("result") or {}
    ids, done = progress.get("ids", {}), progress.get("done", 0)
    try:
        if done == 0:                                   # fresh run: guards. (A resume skips them: we already started.)
            _check_guards(proposal["guards"], crm)
        log = progress.get("log", [])
        for i, act in enumerate(proposal["actions"]):
            if i < done:
                continue
            if act["op"] == "create":
                ids[act["save_as"]] = crm.create_account(_resolve(act["fields"], ids))
                log.append(f"created {ids[act['save_as']]}")
            elif act["op"] == "patch":
                fields = _resolve(act["fields"], ids)
                for k in ("duplicate_of_account", "chow_current_account"):
                    if fields.get(k) == act["account_id"]:
                        raise Blocked(f"Refusing to set {k} on {act['account_id']} to itself.")
                crm.patch_account(act["account_id"], fields)
                log.append(f"patched {act['account_id']}: {sorted(fields)}")
            else:
                raise ValueError(f"unknown op {act['op']}")
            done = i + 1
            store.save_progress(key, {"ids": ids, "done": done, "log": log})
        result = {"ids": ids, "done": done, "log": log}
        store.set_status(key, "applied", result)
        return "applied", result
    except Blocked as e:
        result = {"ids": ids, "done": done, "reason": str(e)}
        store.set_status(key, "blocked", result)
        return "blocked", result
    except CrmError as e:
        result = {"ids": ids, "done": done, "error": str(e), "log": progress.get("log", [])}
        store.set_status(key, "failed", result)
        return "failed", result


def reject(key, store):
    store.set_status(key, "rejected", {"reason": "rejected by reviewer"})
