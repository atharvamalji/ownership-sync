"""Fix address: matched account's address differs from the website beyond formatting
(only possible for street_city / name_city matches; formatting-only differences never get here)."""
from ..normalize import street_key, zip5
from ._util import build, diff, goes_chow

FIELDS = [("billing_street", "street"), ("billing_city", "city"), ("billing_state", "state"), ("billing_zip", "zip")]


def run(ctx):
    for m in ctx.matches:
        a = m.survivor
        if not a or goes_chow(m, ctx) or m.tier == "exact_address":
            continue
        loc, fields, changes = m.location, {}, []
        for crm_f, web_f in FIELDS:
            new, old = getattr(loc, web_f), a[crm_f]
            same = street_key(old) == street_key(new) if web_f == "street" else \
                zip5(old) == zip5(new) if web_f == "zip" else old.strip().lower() == new.strip().lower()
            if not same:
                fields[crm_f] = new
                changes.append(diff(a, crm_f, old, new))
        if fields:
            yield build(
                ctx, type="fix_address", subject=a["account_id"], match=m,
                title=f"Fix the address of '{a['name']}' to match the website",
                actions=[{"op": "patch", "account_id": a["account_id"], "fields": fields}], changes=changes,
                guards=[{"type": "expect", "account_id": a["account_id"], "values": {k: a[k] for k in fields}}])
