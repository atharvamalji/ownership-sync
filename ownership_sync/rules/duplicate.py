"""Duplicates: several CRM accounts at one website address. Keep the survivor, retire the rest.
No merge/delete exists, so: duplicate_of_account -> survivor id, status -> Inactive."""
from ._util import build, diff


def run(ctx):
    for m in ctx.matches:
        s = m.survivor
        for d in m.others:
            if d["duplicate_of_account"] == s["account_id"] and d["status"] == "Inactive":
                continue
            extra = {}
            if (d["lifetime_revenue"] or 0) > 0 or (d["outstanding_ar"] or 0) > 0:
                extra["risk"] = "review"
                extra["review_notes"] = ["This duplicate has billing history; it is only marked Inactive/duplicate "
                                         "(its parent and data are left unchanged)."]
            yield build(
                ctx, type="duplicate", subject=d["account_id"], match=m, extra=extra,
                title=f"{d['billing_city']}: 2 accounts for 1 facility. Keep '{s['name']}', retire '{d['name']}'",
                actions=[{"op": "patch", "account_id": d["account_id"],
                          "fields": {"duplicate_of_account": s["account_id"], "status": "Inactive"}}],
                changes=[diff(d, "duplicate_of_account", d["duplicate_of_account"], s["account_id"]),
                         diff(d, "status", d["status"], "Inactive")],
                guards=[{"type": "not_self", "a": d["account_id"], "b": s["account_id"]},
                        {"type": "expect", "account_id": d["account_id"], "values": {"duplicate_of_account": d["duplicate_of_account"], "status": d["status"]}}])
