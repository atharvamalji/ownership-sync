# Writeup

## Summary

I built **ownership-sync**, a small system that compares Bellhaven's website with the CRM, proposes fixes with evidence,
and writes **only what a human approves**. I ran it on the live CRM copy: 35 website locations, 30 proposals, all reviewed
by me with a written reason, and a fresh run now proposes nothing.

## Matching approach

**The address is the identity.** Names change in a takeover; addresses don't.

| Step | Rule | Reviewer flag |
|---|---|---|
| 1 | Same normalized street + zip (`Ave` = `Avenue`, `NW` = `Northwest`) | no |
| 2 | Same street + city + state, zip differs in the last digits (a typo, like Portsmouth) | **yes** |
| 3 | Same city and the same name once generic words are removed, only for accounts under Bellhaven or with no parent | **yes** |

- A name alone never matches across cities. The CRM's "Amberly Manor" is in Colorado and the website's is in Ohio.
- An account under a *different* parent is never assumed to be the facility on a name alone. It is shown as ruled out,
  and the facility gets a new account (Union Square).
- Several accounts at one address collapse to one survivor, chosen in this order: already under Bellhaven, has revenue,
  Active, has any parent, exact name. The rest get `duplicate_of_account` and Inactive.

## Judgment calls

| Case | What I did | Why |
|---|---|---|
| **Marietta, Tiffin** (revenue and AR > 0) | Left the old account exactly as it is, created a new one under Bellhaven, set `chow_current_account` on the old one | The billing SOP. Both were under Cedar Trail. |
| **Lima, Findlay** (revenue, no AR) | Re-parented directly | The SOP only protects accounts with revenue *and* AR. |
| **Sandusky** ($130k revenue, $5.2k AR) | Only set `chow_current_account` to Millstone's account at the same address. Nothing else changed. | Gone from the website and now held by another parent, so it is a change of ownership. My first design only marked it Needs Review. Reviewing it made me add this rule. |
| **Union Square** | Created a new account, left the Juniper Point look-alike untouched | A wrong re-parent is much harder to undo than an extra account. |
| **Erie, Port Clinton, Monroe, Kettering** | Kept the account with the right parent and ownership history, retired the stray as a duplicate | Old Harborview or Cedar Trail leftovers at one address, with no money on them. |
| **Chesterton, Chagrin Falls, Willow Creek** | Renamed | Exact address, already under Bellhaven, old brand name. |

**What counts as "billing history".** I use a different test in each of three places, matched to how risky a mistake is:

| Where | Test | Reason |
|---|---|---|
| Moving to a new parent | revenue > 0 **and** AR > 0 | The exercise's rule, followed exactly |
| Choosing which duplicate to keep | revenue > 0 | Only breaks ties |
| Deactivating an account that left the website | revenue > 0 **or** AR > 0 | Most cautious: any money trail means Needs Review |

They only disagree for an account with a balance and no revenue. The sandbox has none, so all three agree here.

**The About page is not used.** It has two sentences naming Harborview (joined 2025) and "select communities" from Cedar
Trail (2026), and never which communities. It could add a company-level fact to a takeover card, but it can't settle any
one facility, so the address match stays the evidence.

## Safety

- Nothing writes without approval, and a reason is required to approve or reject.
- A decision is remembered by a key (type, account, exact changes), so decided items are never re-proposed.
- Billing rules and the values the reviewer saw are **re-checked against the live CRM at the moment of approval**.
- **A broken scrape can't cause damage.** The tool proposes deactivating accounts that are no longer on the website. If
  the site is down or its layout changes and the scraper finds almost nothing, every Bellhaven account would look
  "gone". So if a run scrapes fewer than 20 locations (the site lists 35), it stops and records no proposals.

## How I used AI

I built this with Claude Code, directing it and checking its work. I rehearsed the whole review on a local copy of the
CRM first (a read-only snapshot behind a mock API), then did it for real. Checking caught real problems in the first
version, each now fixed and covered by a test (89 in total):

- **Proposal keys included today's date,** so tomorrow's run would have re-proposed anything I rejected.
  *Fix:* dates are stored as a `{today}` placeholder and filled in only when a change is written, so keys never change.
- **After a change of ownership,** the tool wanted to mark the preserved old account as a duplicate.
  *Fix:* accounts already linked by `chow_current_account` or `duplicate_of_account` are left out of matching.
- **The matcher** assumed a same-city look-alike under another parent was the facility.
  *Fix:* a name-only match is allowed only for accounts under Bellhaven or with no parent. Otherwise the look-alike is
  shown as ruled out and the facility gets a new account.
- **The default survivor** among duplicates preferred an account with no parent over one with ownership history.
  *Fix:* "has any parent" is now a step in the survivor order, ahead of exact name.

## Result

On the live CRM, checked read-only against the original snapshot:

- **30 of 30** proposals approved with a reason each, none pending.
- **6 accounts created, 24 edited.** Revenue and AR are untouched on every account, and no account with revenue and AR
  had its parent changed.
- **Every website location has exactly one active Bellhaven account** with the website's name. There are 36 active under
  Bellhaven: the 35 plus Sandusky, which stays because of its billing history and points to Millstone.
- **No account is left at Needs Review.** A fresh run, which scrapes the site again, proposes nothing.

Every decision and its reason is in `data/decisions.md`.

## What I'd build next

- **Contacts and phones.** The phone differs on 23 of 35 matches and nothing says which side is right. The website's phone
  is the facility's main line, not the administrator's, so it shouldn't overwrite a contact. The API can create and edit
  contacts, so add the website's administrator as a contact on new accounts and move contacts on a change of ownership.
- **Audit trail.** Keep a snapshot of each scrape.
- **A shared decision database.** The daily job's memory of past decisions currently lives in a GitHub Actions cache. A
  cache can expire, and then the tool would re-propose items I already decided. A shared database used by both the daily
  job and the review app would make that memory durable.
- **Simpler decision keys.** Build the key only from what a proposal changes, never from notes or dates, so it can't
  change from one day to the next. Today a `{today}` placeholder, filled in when a change is written, keeps it stable.
- **An optional LLM pass** to suggest a call on the low-confidence cards. A human would still decide.

## Time spent

### 3.5 hrs
