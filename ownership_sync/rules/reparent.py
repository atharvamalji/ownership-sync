"""Wrong/missing parent. Implements the billing SOP:

  revenue > 0 AND outstanding AR > 0 -> do NOT touch the account. Create a new account under the correct
                                        parent and point the OLD account's chow_current_account at it.
  otherwise                          -> re-parent the existing account directly.
"""
from ._util import build, diff, goes_chow, needs_parent_change, new_account_fields


def run(ctx):
    for m in ctx.matches:
        a = m.survivor
        if not needs_parent_change(m, ctx):
            continue
        old_parent = a["parent_name"] or "(none)"
        billing = {"lifetime_revenue": a["lifetime_revenue"], "outstanding_ar": a["outstanding_ar"],
                   "rule": "SOP: revenue>0 AND AR>0 => CHOW (preserve old account); else re-parent directly"}
        if goes_chow(m, ctx):
            fields = new_account_fields(
                m.location, ctx, f"Created by ownership-sync {{today}}: CHOW from {a['account_id']}; listed on {m.location.url}")
            yield build(
                ctx, type="chow", subject=a["account_id"], match=m, extra={"billing": billing},
                info=["The old account keeps its contacts. They are not copied to the new account, which starts with none."],
                title=f"'{a['name']}' has billing history, so keep it as is and create a new account under {ctx.operator.NAME}",
                actions=[{"op": "create", "fields": fields, "save_as": "new_id"},
                         {"op": "patch", "account_id": a["account_id"], "fields": {"chow_current_account": "$new_id"}}],
                changes=[{"account": "(new account)", "field": "create", "old": "", "new": f"{m.location.name} under {ctx.operator.NAME}"},
                         diff(a, "chow_current_account", a["chow_current_account"], "<new account id>")],
                guards=[{"type": "sop", "account_id": a["account_id"], "mode": "chow"},
                        {"type": "expect", "account_id": a["account_id"], "values": {"parent_id": a["parent_id"], "chow_current_account": a["chow_current_account"]}},
                        {"type": "no_account_at", "street": m.location.street, "zip": m.location.zip, "parent_id": ctx.operator.PARENT_ID}])
        else:
            yield build(
                ctx, type="reparent", subject=a["account_id"], match=m, extra={"billing": billing},
                title=f"Move '{a['name']}' from {old_parent.replace(' (Parent Account)', '')} to {ctx.operator.NAME}",
                actions=[{"op": "patch", "account_id": a["account_id"], "fields": {"parent_id": ctx.operator.PARENT_ID}}],
                changes=[diff(a, "parent", old_parent, ctx.operator.NAME)],
                guards=[{"type": "sop", "account_id": a["account_id"], "mode": "direct"},
                        {"type": "expect", "account_id": a["account_id"], "values": {"parent_id": a["parent_id"]}}])
