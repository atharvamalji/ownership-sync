"""Link website locations to CRM accounts. Address is the identity; name is only a weak fallback.

Tiers (strongest first); each CRM account is claimed by at most one location:
  exact_address : same normalized street + zip                       (high confidence)
  street_city   : same normalized street + city + state, zip differs (high; zip typo)
  name_city     : same city/state, address differs, names match once
                  generic words are stripped                          (LOW: human must confirm)
Name alone, in a different city, is never a match (e.g. two unrelated "Amberly Manor"s).
"""

from .models import Match
from .normalize import addr_key, name_core, name_similarity, same_name, street_key, zip5

NAME_CITY_MIN = 0.85


def is_parent_account(a, parent_ids):
    return a["account_id"] in parent_ids or "(Parent Account)" in a["name"]


def _billing(a):
    return (a["lifetime_revenue"] or 0) > 0 or (a["outstanding_ar"] or 0) > 0


def choose_survivor(cluster, loc, operator, override=None):
    """Pick which account at one address represents the facility. Returns (survivor, tie_note|None)."""
    def score(a):
        return (
            a["parent_id"] == operator.PARENT_ID,               # already under the right parent
            # Sales history = lifetime revenue > 0. Deliberately revenue only (a ranking tiebreak, not a safety rule);
            # the CHOW rule uses revenue AND AR, the stale rule revenue OR AR. See README "Billing history".
            (a["lifetime_revenue"] or 0) > 0,
            a["status"] == "Active",
            bool(a["parent_id"]),                                # has ownership history (a parent) vs none at all
            same_name(a["name"], loc.name),
            a["billing_street"].strip().lower() == loc.street.strip().lower(),
        )
    chosen = next((a for a in cluster if a["account_id"] == override), None)
    if chosen:                                                 # the reviewer picked the survivor explicitly
        return chosen, None
    ranked = sorted(cluster, key=lambda a: a["account_id"])    # deterministic: lowest id wins exact ties
    best = max(ranked, key=score)                              # max() keeps the first of equal scores
    ties = [a for a in ranked if a is not best and score(a) == score(best)]
    note = None
    if ties:
        note = ("Nothing separates these accounts (same address, no revenue, no billing), so the one to keep was "
                "picked arbitrarily. Either works - just confirm you're happy with this choice.")
    return best, note


def match_locations(locations, accounts, operator, overrides=None):
    """Returns list[Match] (one per location, survivor None when no CRM account exists)."""
    parent_ids = {a["parent_id"] for a in accounts if a["parent_id"]}
    # Accounts already retired (duplicate_of set) or deliberately preserved after a CHOW (chow_current_account set)
    # are settled: they must not be matched, re-parented, renamed or marked duplicate again.
    pool = [a for a in accounts
            if a["account_id"] not in operator.IGNORE_ACCOUNT_IDS and not is_parent_account(a, parent_ids)
            and not a["duplicate_of_account"] and not a["chow_current_account"]]
    claimed, found = set(), {}

    # Tier 1: same street + zip (all accounts at the address form a cluster)
    for loc in locations:
        key = addr_key(loc.street, loc.zip)
        cluster = [a for a in pool if addr_key(a["billing_street"], a["billing_zip"]) == key and a["account_id"] not in claimed]
        if cluster:
            found[loc.url or loc.name] = (cluster, "exact_address",
                                          f"Same street + zip as the website ({loc.street}, {loc.zip}).")
            claimed |= {a["account_id"] for a in cluster}

    # Tier 2: same street + city + state, zip differs
    for loc in locations:
        k = loc.url or loc.name
        if k in found:
            continue
        # The zip may differ (typos happen) but must stay in the same region: first 3 digits equal (45626 ~ 45662).
        cluster = [a for a in pool if a["account_id"] not in claimed
                   and street_key(a["billing_street"]) == street_key(loc.street)
                   and a["billing_city"].lower() == loc.city.lower() and a["billing_state"] == loc.state
                   and zip5(a["billing_zip"])[:3] == zip5(loc.zip)[:3]]
        if cluster:
            found[k] = (cluster, "street_city",
                        f"Same street + city + state; zip differs (CRM {cluster[0]['billing_zip']} vs website {loc.zip}).")
            claimed |= {a["account_id"] for a in cluster}

    # Tier 3: same city + very similar name core, address differs (low confidence).
    # Only for accounts already under this operator or with no parent. An account under a DIFFERENT parent is not
    # assumed to be this facility on name alone (the address must prove an ownership change, as in tiers 1-2);
    # it is recorded as ruled out and the facility gets a "create" proposal instead.
    ruled_out = {}
    for loc in locations:
        k = loc.url or loc.name
        if k in found:
            continue
        in_city = [(name_similarity(a["name"], loc.name), a) for a in pool
                   if a["account_id"] not in claimed and a["billing_city"].lower() == loc.city.lower()
                   and a["billing_state"] == loc.state]
        ruled_out[k] = [a for s, a in in_city if s >= NAME_CITY_MIN and a["parent_id"] not in ("", operator.PARENT_ID)]
        cands = sorted(((s, a) for s, a in in_city if a["parent_id"] in ("", operator.PARENT_ID)), key=lambda t: -t[0])
        if cands and cands[0][0] >= NAME_CITY_MIN and len(name_core(loc.name)) >= 4 \
                and (len(cands) == 1 or cands[1][0] < cands[0][0]):
            a = cands[0][1]
            found[k] = ([a], "name_city",
                        f"No address match, but same city and the name matches once generic words are removed "
                        f"('{name_core(a['name'])}' ~ '{name_core(loc.name)}'). CRM street: {a['billing_street']!r}.")
            claimed.add(a["account_id"])

    out = []
    for loc in locations:
        k = loc.url or loc.name
        if k not in found:
            # CRM accounts that look related but were deliberately NOT matched; the reviewer sees them as full records.
            same_name_elsewhere = [a for a in pool if name_core(a["name"]) == name_core(loc.name) and name_core(loc.name)
                                   and a["billing_city"].lower() != loc.city.lower()]
            other_parent_near = ruled_out.get(k, [])
            rej = [f"{a['account_id']} '{a['name']}' in {a['billing_city']}, {a['billing_state']} "
                   f"(same name, different location - not a match)" for a in same_name_elsewhere]
            rej += [f"{a['account_id']} '{a['name']}' ({a['billing_street']}, {a['billing_city']}) under "
                    f"{(a['parent_name'] or 'no parent').replace(' (Parent Account)', '')}: similar name and same city, but a "
                    f"different street and a different parent, so it is not assumed to be this facility"
                    for a in other_parent_near]
            notes = []
            if other_parent_near:
                a0 = other_parent_near[0]
                notes.append(
                    f"The website lists this facility, but no CRM account sits at its address. The CRM does have a similar "
                    f"account in the same city under a different company: '{a0['name']}' at {a0['billing_street']}, owned by "
                    f"{(a0['parent_name'] or 'another parent').replace(' (Parent Account)', '')}. Because the street and the "
                    f"parent both differ, it was not assumed to be the same facility, so a new account is proposed. "
                    f"Confirm they are really different facilities.")
            out.append(Match(loc, None, [], "none", "No CRM account at this address, and no safe name match in this city.",
                             review_notes=notes, rejected=rej, ruled_out_accounts=other_parent_near + same_name_elsewhere))
            continue
        cluster, tier, reason = found[k]
        override = (overrides or {}).get(k)
        survivor, tie = choose_survivor(cluster, loc, operator, override)
        if override and survivor["account_id"] == override:
            reason += " Survivor chosen by the reviewer."
        notes = [tie] if tie else []
        if tier == "street_city":       # every fallback (non-exact-address) match is flagged for a human
            notes.append(f"Fallback match: the street and city match but the zip differs (CRM {survivor['billing_zip']}, "
                         f"website {loc.zip}). Probably a typo - confirm before changing it.")
        if tier == "name_city":
            notes.append("Low-confidence match (name only, address differs) - verify it is the same facility.")
        out.append(Match(loc, survivor, [a for a in cluster if a is not survivor], tier, reason, notes,
                         overridden=bool(override and survivor["account_id"] == override)))
    return out
