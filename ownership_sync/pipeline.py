"""scrape -> match -> rules -> store. Read-only against the CRM: this module never writes to it."""
import datetime
import importlib
from types import SimpleNamespace

from .match import match_locations
from .models import Location
from .rules import RULES


def generate(operator, accounts, locations, overrides=None, contacts=None):
    """Pure function: (accounts, locations) -> (matches, proposals). Easy to test offline."""
    if len(locations) < operator.MIN_LOCATIONS:
        raise RuntimeError(f"Scrape returned only {len(locations)} locations (< {operator.MIN_LOCATIONS}); "
                           "refusing to propose changes (site down or layout changed?)")
    matches = match_locations(locations, accounts, operator, overrides)
    by_account = {}
    for c in contacts or []:
        by_account.setdefault(c["account_id"], []).append(c)
    ctx = SimpleNamespace(operator=operator, accounts=accounts, locations=locations, matches=matches,
                          contacts_by_account=by_account, today=datetime.date.today().isoformat())
    proposals, seen = [], set()
    for rule in RULES:
        for p in rule.run(ctx):
            if p.key not in seen:
                seen.add(p.key)
                proposals.append(p)
    return matches, proposals


def run(operator, crm, store, locations=None):
    locations = locations if locations is not None else importlib.import_module(operator.SCRAPER).scrape(operator)
    store.set_locations([l.to_dict() for l in locations])
    return _sync(operator, crm, store, locations)


def dry_run(operator, crm, store, locations):
    """Proposals exactly as a real sync would build them (saved overrides included), storing nothing."""
    return generate(operator, crm.list_accounts(), locations, store.overrides(), crm.list_contacts())[1]


DEFAULT = "__default__"


def preview_survivor(operator, crm, store, loc_key, account_id):
    """What would change at one address if the reviewer picked `account_id` (or DEFAULT). Writes nothing."""
    locations = [Location(**d) for d in store.get_locations()]
    accounts = crm.list_accounts()
    contacts = crm.list_contacts()
    current = store.overrides()
    wanted = dict(current)
    if account_id == DEFAULT:
        wanted.pop(loc_key, None)
    else:
        wanted[loc_key] = account_id
    here = lambda props: [p for p in props if p.evidence.get("loc_key") == loc_key]
    before = here(generate(operator, accounts, locations, current, contacts)[1])
    after = here(generate(operator, accounts, locations, wanted, contacts)[1])
    return {"before": len(before), "after": len(after), "titles": [p.title for p in after]}


def regenerate(operator, crm, store):
    """Re-run matching on the last scraped locations (no website hit), e.g. after a survivor swap."""
    return _sync(operator, crm, store, [Location(**d) for d in store.get_locations()])


def _sync(operator, crm, store, locations):
    accounts = crm.list_accounts()
    matches, proposals = generate(operator, accounts, locations, store.overrides(), crm.list_contacts())
    summary = store.sync(proposals)
    summary["locations"] = len(locations)
    summary["by_type"] = {}
    for p in proposals:
        summary["by_type"][p.type] = summary["by_type"].get(p.type, 0) + 1
    return summary
