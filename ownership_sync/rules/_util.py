"""Helpers shared by rules."""
from ..match import is_parent_account
from ..models import Proposal
from ..normalize import addr_key

BRIEF_FIELDS = ["account_id", "name", "parent_id", "parent_name", "billing_street", "billing_city", "billing_state",
                "billing_zip", "phone", "status", "lifetime_revenue", "outstanding_ar", "duplicate_of_account",
                "chow_current_account", "note"]


def brief(a):
    return {k: a.get(k, "") for k in BRIEF_FIELDS}


def gone_accounts(ctx):
    """Active accounts under the operator's parent that are no longer on its website and are not already settled
    (a CHOW link or duplicate link means an earlier decision already dealt with them)."""
    op = ctx.operator
    parent_ids = {a["parent_id"] for a in ctx.accounts if a["parent_id"]}
    matched = {m.survivor["account_id"] for m in ctx.matches if m.survivor}
    matched |= {a["account_id"] for m in ctx.matches for a in m.others}
    return [a for a in ctx.accounts
            if a["parent_id"] == op.PARENT_ID and a["account_id"] not in matched
            and a["account_id"] not in op.IGNORE_ACCOUNT_IDS and not is_parent_account(a, parent_ids)
            and a["status"] == "Active" and not a["chow_current_account"] and not a["duplicate_of_account"]]


def new_owner_candidates(ctx, a):
    """Accounts under a DIFFERENT parent at exactly the same address (street + zip) as `a`: the facility's likely new owner.
    Active ones first, then lowest id, so the choice is deterministic."""
    op = ctx.operator
    parent_ids = {x["parent_id"] for x in ctx.accounts if x["parent_id"]}
    key = addr_key(a["billing_street"], a["billing_zip"])
    found = [o for o in ctx.accounts
             if o["account_id"] != a["account_id"] and o["parent_id"] and o["parent_id"] != op.PARENT_ID
             and not is_parent_account(o, parent_ids) and not o["duplicate_of_account"] and not o["chow_current_account"]
             and addr_key(o["billing_street"], o["billing_zip"]) == key]
    return sorted(found, key=lambda o: (o["status"] != "Active", o["account_id"]))


def has_billing_history(a):
    """SOP: revenue history AND outstanding AR > 0 => the old account must be preserved (CHOW path).
    (Not the only 'billing history' test on purpose: survivor choice uses revenue only, stale uses revenue OR AR.)"""
    return (a["lifetime_revenue"] or 0) > 0 and (a["outstanding_ar"] or 0) > 0


def needs_parent_change(m, ctx):
    return bool(m.survivor) and m.survivor["parent_id"] != ctx.operator.PARENT_ID


def goes_chow(m, ctx):
    return needs_parent_change(m, ctx) and has_billing_history(m.survivor)


def new_account_fields(loc, ctx, note):
    """Fields for a brand-new CRM account built from a website listing, under the operator's parent."""
    care = next((ctx.operator.CARE_TYPE_MAP[c] for c in loc.care if c in ctx.operator.CARE_TYPE_MAP), "")
    return {"name": loc.name, "parent_id": ctx.operator.PARENT_ID, "billing_street": loc.street,
            "billing_city": loc.city, "billing_state": loc.state, "billing_zip": loc.zip, "care_type": care,
            "phone": loc.phone, "status": "Active", "note": note}


def website_evidence(loc):
    return loc.to_dict()


def build(ctx, *, type, title, subject, actions, changes, guards, match=None, extra=None, risk="low", info=None):
    ev = {"match": None, "website": None, "crm": []}
    if match is not None:
        ev["website"] = website_evidence(match.location)
        ev["group"] = {"key": match.location.url or match.location.name, "label": match.location.name}
        ev["match"] = {"tier": match.tier, "reason": match.reason}
        if match.review_notes:
            risk = "review"
            ev["review_notes"] = list(match.review_notes)
        if match.survivor:
            ev["crm"].append({"role": "survivor", **brief(match.survivor)})
        ev["crm"] += [{"role": "same-address", **brief(a)} for a in match.others]
        ev["crm"] += [{"role": "ruled-out", **brief(a)} for a in match.ruled_out_accounts]
        if match.survivor and match.others:
            ev["loc_key"] = match.location.url or match.location.name
            ev["survivor_id"] = match.survivor["account_id"]
            ev["survivor_overridden"] = match.overridden
            ev["cluster"] = [{"account_id": a["account_id"], "name": a["name"],
                              "parent_name": (a["parent_name"] or "(no parent)").replace(" (Parent Account)", "")}
                             for a in [match.survivor] + match.others]
    if extra:
        for k, v in extra.items():
            if k == "risk":
                risk = v
            elif k == "crm":
                ev["crm"] += v
            else:
                ev[k] = v
    if info:
        ev["info"] = list(info)               # plain, non-alarming notes shown under "Proposed change"
    by_account = getattr(ctx, "contacts_by_account", None) or {}
    for rec in ev["crm"]:                      # people on file for each CRM account (display only)
        rec["contacts"] = [{k: c.get(k, "") for k in ("name", "title", "email", "phone")}
                           for c in by_account.get(rec["account_id"], []) if c.get("is_active", True)]
    return Proposal(type, title, subject, actions, changes, guards, ev, risk)


def diff(account, field, old, new):
    return {"account": f"{account['name']} ({account['account_id']})", "field": field, "old": old, "new": new}
