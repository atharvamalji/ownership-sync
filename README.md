# ownership-sync

Keeps CRM **facility -> parent company** links accurate. It compares an operator's public website (the source of truth)
with the CRM, proposes fixes **with evidence**, and writes **only what a human approves**. Built for the Bellhaven
take-home exercise (a fictional operator), but nothing operator-specific lives in the code: it is all in `operators/`.

![The review app: a proposal with its evidence, applied to the live CRM copy](docs/assets/dashboard.jpg)

*The review app after the live run: every proposal is listed with its evidence, flagged when a judgment call is needed
(here Sandusky, a likely sale), and written to the CRM only after a human approves it.*

**See the final state exactly as submitted** (no setup, no CRM needed):

```powershell
pip install -r requirements.txt
py review.py --submitted               # http://127.0.0.1:5000 - 30 applied, 0 pending, each with its evidence and reason
```

This opens `data/submitted.db`, a copy of the decision store from the run on the live CRM copy. The corrected CRM itself is
the graded end state; this is the record of how it got there. To run the pipeline yourself, use the quick start below.

## Quick start

```powershell
pip install -r requirements.txt
py local-crm/mock_server.py            # local copy of the CRM (121 accounts) on :4010. Safe to break; POST /__reset restores it
py sync.py                             # scrape the site + match against the CRM -> records proposals (never writes to the CRM)
py review.py                           # review app at http://127.0.0.1:5000 (approve / reject; approvals write to the CRM)
py export_decisions.py                 # every decision with its reason -> data/decisions.md and data/decisions.json
py -m unittest discover -s tests -t .  # 89 tests
```

The default target is the **local mock**. To use the real CRM set `CRM_BASE` and `CRM_TOKEN` (environment or `.env`,
never committed). The app then shows a red **LIVE CRM** badge and asks for an extra confirmation on every approval.
Mock and live use separate decision databases (`data/bellhaven-mock.db` / `-live.db`).

The review app is React + TypeScript + Tailwind (`ui/`). The built app in `ui/dist` is committed, so Node is only needed
to change it (`cd ui; npm install; npm run dev` for hot reload, `npm run build` to rebuild).

## How it works

```
sources/<operator>.py (scrape) --\
                                  >-- match.py --> rules/* --> store.py (SQLite) --> review app (a human decides)
crm.py (read accounts, contacts) -/                                                     |
                                                                          apply.py --> crm.py   (the ONLY writer)
```

**Matching** (`match.py`) - the address is the identity:
1. same normalized street + zip (so `Ave`=`Avenue`, `NW`=`Northwest`);
2. same street + city + state with a zip in the same region (a typo like 45626/45662), flagged for review;
3. same city + the same name once generic words are stripped, only for accounts already under the operator or with no
   parent, flagged for review. An account under a *different* parent is never assumed to be the facility on a name alone:
   it is shown as "ruled out" and the facility gets a `create` instead.
A name in another city or state never matches (two unrelated "Amberly Manor"s).

**Several accounts at one address** -> one survivor, the rest are duplicates. Survivor order: already under the right
parent > billing history > Active > has any parent (ownership history) > exact name > exact street > lowest id (a tie
here is flagged). The reviewer can override the choice per address, after a preview of what it would change.

**Proposal types** (each is a rule in `rules/`; add a case = add a file and list it in `rules/__init__.py`):

| Type | When | Writes |
|---|---|---|
| `rename` | CRM name differs from the website's | `name` |
| `reparent` | wrong or missing parent | `parent_id` (direct, when the billing rule allows it) |
| `chow` | wrong parent **and** revenue > 0 **and** AR > 0 | creates a new account under the right parent; sets `chow_current_account` on the old one; the old account is left exactly as it is |
| `fix_address` | fallback match whose address really differs | address fields |
| `duplicate` | several accounts at one website address | `duplicate_of_account` -> survivor, `status` Inactive |
| `create` | on the website, no CRM account | new account (with the website's address, phone, care type) |
| `stale` | under the operator but gone from the website, nobody else at that address | `status` Inactive (Needs Review if it has any billing history) + a dated note |
| `chow_link` | gone from the website **and** another parent holds the same address **and** revenue > 0 and AR > 0 | only `chow_current_account` -> the new owner's account |
| `retire` | same, without billing history | `duplicate_of_account` -> the new owner's account, Inactive |
| `reactivate` | listed on the website but not Active | `status` Active |

`chow_link` / `retire` are inferences (the site never says "sold"), so they are always flagged.

## Billing SOP and what "billing history" means
Moving an account to another parent when `lifetime_revenue > 0 AND outstanding_ar > 0` => **never** change its parent;
leave it as is, create/point to the account under the correct parent, and set `chow_current_account` on the old one.
Otherwise re-parent directly. The SOP is **re-checked against live data at approval time**.

"Billing history" is deliberately three tests, each matched to its risk:

| Where | Test | Why |
|---|---|---|
| Billing SOP (CHOW vs direct) | revenue > 0 **AND** AR > 0 | the exercise's rule |
| Survivor among duplicates | revenue > 0 | a ranking tiebreak, not a safety rule |
| Stale accounts | revenue > 0 **OR** AR > 0 | cautious: any money trail means "needs review", never a blind deactivate |

They only disagree for an account that owes money but has no revenue; the snapshot has none.

## Safety
* **Nothing writes without approval**, and **a written reason is required** to approve or reject (enforced on the server,
  single, group and bulk). Reasons are stored with the decision and exported for the writeup.
* **Re-runs are safe, including across days.** A proposal's key is a hash of (type, subject, exact writes); decided ones
  (applied / rejected / blocked / failed) are never re-proposed. Dates are stored as a `{today}` placeholder and filled in
  only when written, so a key never changes from one day to the next.
* **Guards re-checked on the live CRM at approval:** the fields still hold the values the reviewer saw; the billing SOP;
  no account is ever linked to itself (the API would allow it); no create if the address already exists under the target
  parent. A CHOW that fails halfway resumes without creating a second account.
* **A broken scrape cannot cause damage:** fewer than 20 locations aborts the run, so a website outage can't mass-deactivate.
* Accounts already retired or preserved by a CHOW are excluded from matching, so the tool never re-touches its own work.
* Cards of one facility are grouped; "Approve all" applies them in a safe order and stops at the first problem.

## Optional: rehearse on the mock, then review the real CRM with hints
Off by default. Run the whole review on the local mock first, then `py export_decisions.py`. Starting `py review.py --rehearsal`
then shows, on every still-open card that matches an earlier decision, **"Rehearsal on the mock: approved - <reason>"**
with a *Use this reason* button (matched by proposal key, or by type + subject when a card was regenerated). A card whose
writes differ from the earlier one is called out. The hints are display only: nothing is decided or written until you
click, and a hint never counts as the required reason. `py practice.py` starts a throwaway mock with hints on, for
rehearsing a demo. (`data/decisions.json` in this repo holds the decisions made on the live CRM copy.)

## Daily schedule
`.github/workflows/daily-sync.yml` (cron 11:00 UTC, also a plain cron line in its comments). It runs the tests, then
`sync.py`, which only records proposals. The decision database must persist between runs (the workflow uses a cache as a
stand-in; in production use a shared database).

## Layout
```
operators/bellhaven.py     everything operator-specific (name, site, parent account id, ignore list)
ownership_sync/            crm.py  sources/  normalize.py  match.py  rules/  pipeline.py  store.py  apply.py  web/
ui/                        React + TypeScript + Tailwind source (dist/ is the committed build)
local-crm/                 snapshot.json (read-only copy of the sandbox CRM) + mock_server.py + snapshot.py
tests/                     89 tests (run against the snapshot and an in-process mock CRM)
sync.py  review.py  export_decisions.py
data/decisions.md|json     the decisions made on the mock, with reasons
WRITEUP.md                 approach, AI use, what's next
```

## Add another operator
Copy `operators/bellhaven.py`, add a scraper in `ownership_sync/sources/` that returns `Location`s, then
`py sync.py --operator <key>`.

## Known limits / next
Phone, care-type and contact-person drift are shown to the reviewer but not proposed (the phone differed on 23 of 35
matched accounts and the data gives no way to tell which is right); contacts are not moved on a CHOW; the About page
(which names the companies that joined Bellhaven) is not scraped; matching is deterministic rules only (an LLM could triage
the low-confidence cases); the Actions cache is a stand-in for a shared decision database.
