"""Stale: accounts under the operator's parent that no longer appear on its website.

Never re-parents or deletes. With billing history -> Needs Review (a human/billing decides);
with none -> Inactive. A note records why. If a different parent owns an account in the same
city, that is surfaced as a hint about where the facility went.
"""
from ..match import is_parent_account
from ._util import brief, build, diff, gone_accounts, new_owner_candidates


def run(ctx):
    op = ctx.operator
    parent_ids = {a["parent_id"] for a in ctx.accounts if a["parent_id"]}
    for a in gone_accounts(ctx):
        if new_owner_candidates(ctx, a):
            continue                      # same address now exists under another parent: handled by moved_away
        # Cautious on purpose: ANY money trail (revenue OR AR) means "flag for a person", never deactivate blindly.
        billing = (a["lifetime_revenue"] or 0) > 0 or (a["outstanding_ar"] or 0) > 0
        status = "Needs Review" if billing else "Inactive"
        note = f"[ownership-sync {{today}}] Not listed on {op.SITE}; {'billing history exists - needs review' if billing else 'no billing history'}."
        new_note = (a["note"] + "\n" if a["note"] else "") + note
        hints = [{"role": "possible-new-owner", **brief(o)} for o in ctx.accounts
                 if o["parent_id"] and o["parent_id"] != op.PARENT_ID and o["billing_city"].lower() == a["billing_city"].lower()
                 and o["billing_state"] == a["billing_state"] and not is_parent_account(o, parent_ids)]
        yield build(
            ctx, type="stale", subject=a["account_id"], risk="review" if billing else "low",
            extra={"billing": {"lifetime_revenue": a["lifetime_revenue"], "outstanding_ar": a["outstanding_ar"]},
                   "group": {"key": f"acct:{a['account_id']}", "label": a["name"]},
                   **({"review_notes": ["It has revenue and an unpaid balance, so it is only flagged Needs Review, "
                                        "not deactivated. The old owner may have sold it - check with billing."]} if billing else {}),
                   "crm": [{"role": "stale-account", **brief(a)}] + hints,
                   "match": {"tier": "none", "reason": f"Under {op.NAME} in the CRM but not on its website (checked by address, then city+name)."}},
            title=f"'{a['name']}' is no longer on the website - mark it {status}",
            actions=[{"op": "patch", "account_id": a["account_id"], "fields": {"status": status, "note": new_note}}],
            changes=[diff(a, "status", a["status"], status), diff(a, "note", a["note"], new_note.replace("{today}", ctx.today))],
            guards=[{"type": "expect", "account_id": a["account_id"], "values": {"status": a["status"], "parent_id": a["parent_id"]}}])
