"""Rename: the CRM name differs from the name the operator publishes."""
from ._util import build, diff, goes_chow


def run(ctx):
    for m in ctx.matches:
        a = m.survivor
        if not a or goes_chow(m, ctx) or a["name"].strip() == m.location.name.strip():
            continue                      # (CHOW path: the old account is left exactly as is)
        yield build(
            ctx, type="rename", title=f"Rename '{a['name']}' to '{m.location.name}'", subject=a["account_id"], match=m,
            actions=[{"op": "patch", "account_id": a["account_id"], "fields": {"name": m.location.name}}],
            changes=[diff(a, "name", a["name"], m.location.name)],
            guards=[{"type": "expect", "account_id": a["account_id"], "values": {"name": a["name"]}}])
