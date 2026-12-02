// Shapes returned by the Flask JSON API (see ownership_sync/web/app.py and ownership_sync/models.py).

export type Status = "pending" | "applied" | "rejected" | "blocked" | "failed" | "superseded";
export const STATUSES: Status[] = ["pending", "applied", "rejected", "blocked", "failed", "superseded"];

export interface AccountBrief {
  account_id: string;
  name: string;
  parent_id: string;
  parent_name: string;
  billing_street: string;
  billing_city: string;
  billing_state: string;
  billing_zip: string;
  status: string;
  lifetime_revenue: number;
  outstanding_ar: number;
  duplicate_of_account: string;
  chow_current_account: string;
  note: string;
}
export interface Contact { name: string; title: string; email: string; phone: string }
export interface CrmEvidence extends AccountBrief { role: string; phone?: string; contacts?: Contact[] }

export interface Website {
  name: string; street: string; city: string; state: string; zip: string;
  care: string[]; phone: string; url: string;
  administrator?: string;
}

export interface Change { account: string; field: string; old: unknown; new: unknown }

export interface Evidence {
  match?: { tier: string; reason: string } | null;
  website?: Website | null;
  crm?: CrmEvidence[];
  review_notes?: string[];
  info?: string[];               // plain, non-alarming notes (e.g. what happens to contacts on a CHOW)
  group?: { key: string; label: string };   // the facility this change belongs to (cards of one facility are decided together)
  billing?: { lifetime_revenue: number; outstanding_ar: number; rule?: string };
  rejected_candidates?: string[];
  // present when several CRM accounts share the address (drives the "real account" dropdown)
  loc_key?: string;
  survivor_id?: string;
  survivor_overridden?: boolean;   // the reviewer chose the account to keep (not the suggested one)
  cluster?: { account_id: string; name: string; parent_name: string }[];
}

export interface Result { log?: string[]; reason?: string; error?: string }

export interface Proposal {
  key: string;
  type: string;
  title: string;
  subject: string;
  risk: "low" | "review";
  status: Status;
  changes: Change[];
  evidence: Evidence;
  result?: Result | null;
  reason?: string | null;          // the reviewer's stated reason for the decision
  // what was decided on the mock run for this same card (a hint only; the reviewer still decides)
  rehearsal?: { decision: "applied" | "rejected"; reason: string; matched_by: "key" | "subject"; same_writes: boolean };
}

export interface Summary {
  counts: Partial<Record<Status, number>>;
  crm_base: string;
  is_local: boolean;
  operator: string;
  rehearsal?: number;               // how many earlier (mock) decisions were loaded as hints
}

export interface ActResult { key?: string; ok: boolean; status?: Status; message: string }
export const MIN_REASON = 4;       // characters; the server enforces the same minimum
export type Action = "approve" | "reject" | "reopen";

/** Result of approving/rejecting every open card of one facility. */
export interface GroupResult {
  ok: boolean;
  message?: string;
  skipped: number;                                   // cards left pending because an earlier one did not apply
  results: { ok: boolean; status?: Status; message: string; title: string }[];
}

/** Effect of a survivor choice at one address, computed without changing anything. */
export interface Preview { ok: boolean; message?: string; before: number; after: number; titles: string[] }
export const DEFAULT_SURVIVOR = "__default__";   // "use the suggested account" (clears the override)
