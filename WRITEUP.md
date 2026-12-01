# Writeup (DRAFT - fill the bracketed parts after the live run)

**Matching approach.** The address is the identity. A website location matches a CRM account on normalized street + zip
(so `Ave`/`Avenue` and `NW`/`Northwest` agree); a street + city match with a typo'd zip and a same-city name match are
fallbacks and are always flagged for review. A name alone never matches across cities (the CRM's "Amberly Manor" is in
Colorado, the website's in Ohio), and an account under a *different* parent is never assumed to be the facility on a name
alone (Union Square), so those facilities get a new account instead. Several accounts at one address collapse to one
survivor (already under Bellhaven > billing history > Active > has a parent > exact name) and the rest are retired with
`duplicate_of_account` + Inactive. Everything becomes a proposal with its evidence; nothing writes until a human approves
it and gives a reason.

**Judgment calls worth defending.**
- *Takeover leftovers* (Erie, Port Clinton, Monroe, Kettering): a Bellhaven-named account and an old Harborview or Cedar
  Trail record at one address. I kept the account that carries the right parent and ownership history and retired the
  stray; no money on any of them, so nothing needed preserving.
- *Billing SOP* (Marietta, Tiffin): revenue **and** AR > 0, so the old account is left exactly as it is, a new account is
  created under Bellhaven and `chow_current_account` points to it. Lima and Findlay have revenue but no AR, so they were
  re-parented directly, as the SOP says.
- *Sandusky*: gone from the website, $130k revenue / $5.2k AR, and Millstone holds an account at the **same address**.
  That is a change of ownership to another parent, so the SOP applies: only `chow_current_account` was set to Millstone's
  existing account; nothing else on the old account was touched. My first design only marked it "Needs Review"; the
  review made me add this rule.
- *Union Square*: similar name under Juniper Point at a different street. Created a new account and left theirs alone;
  a wrong re-parent is much harder to undo than an extra account.
- *Willow Creek / Chesterton / Chagrin Falls*: exact address, already under Bellhaven, old brand name: renamed.
- "Billing history" is deliberately three tests (SOP: revenue AND AR; survivor: revenue; stale: revenue OR AR); see README.

**How I used AI.** I built this with Claude Code, directing it and checking its work rather than accepting it. I reviewed
all 31 proposals myself in the review app and gave a reason for each. Checking caught real problems the first version had:
proposal keys contained today's date (so tomorrow's run would have re-proposed anything I rejected); after a CHOW the tool
wanted to mark the preserved old account a duplicate; the matcher assumed a same-city look-alike under another parent was
the facility; and the default survivor among duplicates preferred an account with no parent over one with the ownership
history. Each is now a test (81 in total) and a verified fix. I also ran an end-state audit of the mock CRM against the
original snapshot (every edit traces to an approved proposal; revenue and AR untouched; one active account per website
location, plus the three CHOW-preserved ones the SOP says to leave).

**Result.** [LIVE: N proposals reviewed, X approved, Y rejected; end-state audit result.] On the local mock copy: 35
website locations, 30 changes applied, 1 rejected, a fresh run proposes nothing.

**What I'd build next.** Scrape the About page for which companies joined Bellhaven (it names Harborview and Cedar Trail)
and use it as evidence; surface phone and contact-person drift (the phone differed on 23 of 35 matches); move contacts on a
CHOW; keep a snapshot of each scrape for audit; a shared decision database instead of the Actions cache; and an optional
LLM pass to triage the low-confidence cases for the reviewer.

**Time spent.** [YOUR HONEST ESTIMATE]
