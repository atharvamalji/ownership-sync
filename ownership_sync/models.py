"""Shared data shapes."""
from dataclasses import dataclass, field, asdict


@dataclass
class Location:
    """One facility as listed on the operator's website (the source of truth)."""
    name: str
    street: str
    city: str
    state: str
    zip: str
    care: list = field(default_factory=list)
    phone: str = ""
    url: str = ""
    administrator: str = ""      # shown to the reviewer as context; never used for matching

    def to_dict(self):
        return asdict(self)


@dataclass
class Proposal:
    """One reviewable change. Fully declarative: `actions` is exactly what gets written on approval.

    actions : [{"op":"patch","account_id":..,"fields":{..}} | {"op":"create","fields":{..},"save_as":"new_id"}]
              ("$new_id" inside a later patch is replaced by the id returned by the create)
    guards  : re-checked against the LIVE CRM at approval time (see apply.py)
    changes : human-readable diff for the UI [{"account","field","old","new"}]
    risk    : "low" | "review"  (review = a human should look closer)
    """
    type: str
    title: str
    subject: str                      # account_id, or location key for create proposals
    actions: list
    changes: list
    guards: list
    evidence: dict
    risk: str = "low"

    @property
    def key(self) -> str:
        import hashlib, json
        raw = json.dumps([self.type, self.subject, self.actions], sort_keys=True)
        return hashlib.sha1(raw.encode()).hexdigest()[:16]


@dataclass
class Match:
    """A website location linked to CRM account(s).

    survivor: the account that represents the location (None => no CRM account yet)
    others:   other CRM accounts at the same address (duplicates of survivor)
    tier:     exact_address | street_city | name_city | none
    """
    location: Location
    survivor: dict | None
    others: list
    tier: str
    reason: str
    review_notes: list = field(default_factory=list)  # reasons a human should look closer
    rejected: list = field(default_factory=list)       # candidates considered and ruled out
    overridden: bool = False                           # survivor was chosen by the reviewer, not the ranking
    ruled_out_accounts: list = field(default_factory=list)  # CRM accounts considered but not matched (shown as records)
