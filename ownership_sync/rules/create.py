"""Create: a location on the website with no CRM account."""
from ._util import build, new_account_fields


def run(ctx):
    for m in ctx.matches:
        if m.survivor:
            continue
        loc = m.location
        fields = new_account_fields(loc, ctx, f"Created by ownership-sync {{today}} from {loc.url}")
        extra = {"rejected_candidates": m.rejected} if m.rejected else {}
        yield build(
            ctx, type="create", subject=f"loc:{loc.url or loc.name}", match=m, extra=extra,
            title=f"Add '{loc.name}' ({loc.city}, {loc.state}) - it's on the website but has no CRM account",
            actions=[{"op": "create", "fields": fields, "save_as": "new_id"}],
            changes=[{"account": "(new account)", "field": "create", "old": "", "new": f"{loc.name}, {loc.street}, {loc.city} {loc.state} {loc.zip}"}],
            guards=[{"type": "no_account_at", "street": loc.street, "zip": loc.zip, "parent_id": ctx.operator.PARENT_ID}])
