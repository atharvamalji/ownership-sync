"""Reactivate: the operator lists the facility, but its CRM account is Inactive / Needs Review."""
from ._util import build, diff, goes_chow


def run(ctx):
    for m in ctx.matches:
        a = m.survivor
        if not a or goes_chow(m, ctx) or a["status"] == "Active" or a["duplicate_of_account"]:
            continue
        yield build(
            ctx, type="reactivate", subject=a["account_id"], match=m,
            title=f"Reactivate '{a['name']}' - the website lists it but the CRM says {a['status']}",
            actions=[{"op": "patch", "account_id": a["account_id"], "fields": {"status": "Active"}}],
            changes=[diff(a, "status", a["status"], "Active")],
            guards=[{"type": "expect", "account_id": a["account_id"], "values": {"status": a["status"]}}])
