"""Moved away: an account under the operator's parent that is no longer on its website, while ANOTHER parent holds an
account at exactly the same address. That is the signature of a change of ownership (the facility was sold), and the
new owner's account already exists, so nothing needs to be created.

  revenue > 0 AND AR > 0 -> billing SOP: leave the old account exactly as it is (no parent, status or note change) and
                            set chow_current_account on it to the new owner's account.           type "chow_link"
  otherwise              -> the SOP would re-parent, but that would leave two accounts at one address under the new
                            owner; so retire the old one as a duplicate of the new owner's account.    type "retire"

Both are inferences (the website never says the facility was sold), so both are always flagged for a person.
"""
from ._util import brief, build, diff, gone_accounts, has_billing_history, new_owner_candidates


def _parent(a):
    return (a["parent_name"] or "another company").replace(" (Parent Account)", "")


def run(ctx):
    op = ctx.operator
    for a in gone_accounts(ctx):
        owners = new_owner_candidates(ctx, a)
        if not owners:
            continue
        o = owners[0]
        billing = {"lifetime_revenue": a["lifetime_revenue"], "outstanding_ar": a["outstanding_ar"]}
        notes = [f"The website no longer lists this facility, but {_parent(o)} has an account at exactly the same address "
                 f"('{o['name']}'). That looks like a sale, but nothing on the website says so - confirm before approving."]
        if len(owners) > 1:
            notes.append(f"{len(owners)} accounts under other parents share this address; the first active one was picked.")
        base = dict(
            subject=a["account_id"],
            risk="review",                      # an inference, so a person always confirms (the notes alone do not set the flag)
            extra={"billing": {**billing, "rule": "SOP: revenue>0 AND AR>0 => preserve the old account; else it can be retired"},
                   "group": {"key": f"acct:{a['account_id']}", "label": a["name"]},
                   "review_notes": notes,
                   "crm": [{"role": "stale-account", **brief(a)}, {"role": "new-owner-account", **brief(o)}],
                   "match": {"tier": "none", "reason": f"Under {op.NAME} in the CRM but not on its website; the same address "
                                                      f"(street + zip) is held by {_parent(o)}."}})
        if has_billing_history(a):
            yield build(
                ctx, type="chow_link", **base,
                title=f"'{a['name']}' moved to {_parent(o)}: link it to '{o['name']}' and change nothing else",
                info=["Billing needs the old account preserved, so its parent, status and note are not touched. "
                      "Only the link to the new owner's account is added; its contacts stay with it."],
                actions=[{"op": "patch", "account_id": a["account_id"], "fields": {"chow_current_account": o["account_id"]}}],
                changes=[diff(a, "chow_current_account", a["chow_current_account"], f"{o['name']} ({o['account_id']})")],
                guards=[{"type": "sop", "account_id": a["account_id"], "mode": "chow"},
                        {"type": "not_self", "a": a["account_id"], "b": o["account_id"]},
                        {"type": "expect", "account_id": a["account_id"],
                         "values": {"chow_current_account": a["chow_current_account"], "parent_id": a["parent_id"]}},
                        {"type": "expect", "account_id": o["account_id"], "values": {"parent_id": o["parent_id"]}}])
        else:
            if (a["lifetime_revenue"] or 0) > 0 or (a["outstanding_ar"] or 0) > 0:
                base["extra"]["review_notes"] = notes + [
                    "It has some billing history (not both revenue and AR), so it is only marked Inactive and linked; nothing is deleted."]
            yield build(
                ctx, type="retire", **base,
                title=f"'{a['name']}' moved to {_parent(o)}: retire it as a duplicate of '{o['name']}'",
                info=["The assignment's rule would re-parent this account, but an account for the facility already exists under "
                      "the new owner, so re-parenting would leave two accounts at one address. It is retired and linked instead."],
                actions=[{"op": "patch", "account_id": a["account_id"],
                          "fields": {"duplicate_of_account": o["account_id"], "status": "Inactive"}}],
                changes=[diff(a, "duplicate_of_account", a["duplicate_of_account"], f"{o['name']} ({o['account_id']})"),
                         diff(a, "status", a["status"], "Inactive")],
                guards=[{"type": "not_self", "a": a["account_id"], "b": o["account_id"]},
                        {"type": "expect", "account_id": a["account_id"],
                         "values": {"duplicate_of_account": a["duplicate_of_account"], "status": a["status"], "parent_id": a["parent_id"]}},
                        {"type": "expect", "account_id": o["account_id"], "values": {"parent_id": o["parent_id"]}}])
