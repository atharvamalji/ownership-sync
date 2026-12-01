"""Rule registry. A rule is `run(ctx) -> iterable[Proposal]`. To add a case, add a module and list it here."""
from . import create, duplicate, fix_address, moved_away, reactivate, rename, reparent, stale

RULES = [reparent, rename, fix_address, duplicate, create, stale, moved_away, reactivate]
