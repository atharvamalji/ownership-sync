import { useEffect, useRef, useState, type ReactNode } from "react";
import { DEFAULT_SURVIVOR, MIN_REASON, type Action, type AccountBrief, type Change, type Contact, type Evidence, type Preview, type Proposal, type Status } from "./types";
import { btn, btnNo, btnOk, pill } from "./ui";

const money = (n: number) => "$" + (n || 0).toLocaleString();
const addr = (a: AccountBrief) => [a.billing_street, `${a.billing_city} ${a.billing_state} ${a.billing_zip}`].filter(Boolean).join(", ");
const Kbd = ({ children }: { children: ReactNode }) => (
  <kbd className="ml-1 border border-current px-1.5 font-mono text-[11px] font-semibold opacity-70">{children}</kbd>
);

/* ---------------- queue row (left pane) ---------------- */
interface RowProps {
  p: Proposal;
  selected: boolean;
  checked: boolean;
  selectable: boolean;
  onSelect: () => void;
  onCheck: () => void;
}

export function Row({ p, selected, checked, selectable, onSelect, onCheck }: RowProps) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { if (selected) ref.current?.scrollIntoView({ block: "nearest" }); }, [selected]);
  return (
    <div
      ref={ref}
      data-type={p.type}
      onClick={onSelect}
      className={`flex cursor-pointer items-start gap-2.5 border-b border-l-4 border-b-line px-3.5 py-3 hover:bg-soft ${
        selected ? "border-l-(--tc) bg-[color-mix(in_srgb,var(--tc)_9%,var(--card))]" : "border-l-transparent"
      }`}
    >
      {selectable && (
        <input type="checkbox" className="mt-1" checked={checked} onClick={(e) => e.stopPropagation()} onChange={onCheck} />
      )}
      <div className="min-w-0 flex-1">
        <div className="line-clamp-2 font-medium leading-snug">{p.title}</div>
        <div className="mt-1 flex items-center gap-2">
          <span className={pill}>{p.type}</span>
          {p.risk === "review" && <span className="text-[11.5px] font-bold text-warn">⚑ check</span>}
          {p.rehearsal && <span className="text-[11.5px] text-mut">rehearsed: {p.rehearsal.decision === "applied" ? "approve" : "reject"}</span>}
        </div>
      </div>
    </div>
  );
}

/* ---------------- detail (right pane): plain statement-style layout ---------------- */
const label = (s: string) => {
  const t = s.replace(/_/g, " ");
  return t[0].toUpperCase() + t.slice(1);
};
const TIER: Record<string, string> = {
  exact_address: "Exact address",
  street_city: "Street and city match, zip differs",
  name_city: "Name only (address differs)",
  none: "No match found",
};
const ROLE: Record<string, string> = {
  survivor: "CRM, account kept",
  "same-address": "CRM, same address",
  "stale-account": "CRM",
  "possible-new-owner": "CRM, other parent",
  "ruled-out": "CRM, similar account (not matched)",
  "new-owner-account": "CRM, same address, other parent",
};
const th = "pb-2 pr-4 text-left font-medium text-mut";
const td = "border-t border-line py-2 pr-4 align-top";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-7 border-t border-line pt-4">
      <h3 className="mb-3 text-sm font-semibold">{title}</h3>
      {children}
    </section>
  );
}

function Fields({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[150px_1fr] gap-x-6 gap-y-2 text-sm">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-mut">{k}</dt>
          <dd>{v}</dd>
        </div>
      ))}
    </dl>
  );
}

function Changes({ changes }: { changes: Change[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr><th className={th}>Account</th><th className={th}>Field</th><th className={th}>Current</th><th className={th}>New</th></tr>
        </thead>
        <tbody>
          {changes.map((c, i) => (
            <tr key={i}>
              <td className={td}>{c.account}</td>
              <td className={`${td} text-mut`}>{c.field}</td>
              <td className={`${td} text-mut`}>{c.old ? String(c.old) : "—"}</td>
              <td className={`${td} font-semibold`}>{String(c.new)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Record({ source, name, rows }: { source: string; name: string; rows: [string, ReactNode][] }) {
  return (
    <div className="border-t border-line py-3 first:border-t-0 first:pt-0">
      <div className="mb-2 flex items-baseline justify-between gap-4">
        <div className="font-medium">{name}</div>
        <div className="shrink-0 text-sm text-mut">{source}</div>
      </div>
      <Fields rows={rows} />
    </div>
  );
}

function Contacts({ list }: { list?: Contact[] }) {
  if (!list?.length) return <span className="text-mut">None on file</span>;
  return (
    <ul className="space-y-1">
      {list.map((c, i) => (
        <li key={i}>
          {c.name}{c.title ? `, ${c.title}` : ""}
          <span className="text-mut"> · {[c.phone, c.email].filter(Boolean).join(" · ") || "no phone or email"}</span>
        </li>
      ))}
    </ul>
  );
}

function Records({ ev }: { ev: Evidence }) {
  const w = ev.website;
  return (
    <div>
      {w && (
        <Record
          source="Website"
          name={w.name}
          rows={[
            ["Address", `${w.street}, ${w.city}, ${w.state} ${w.zip}`],
            ["Administrator", w.administrator || "—"],
            ["Phone", w.phone || "—"],
            ["Care offered", w.care.join(", ") || "—"],
            ["Page", <a key="p" className="text-acc" href={w.url} target="_blank" rel="noopener noreferrer">Open the website page</a>],
          ]}
        />
      )}
      {(ev.crm ?? []).map((a) => (
        <Record
          key={a.account_id + a.role}
          source={ROLE[a.role] ?? "CRM"}
          name={a.name}
          rows={[
            ["Address", addr(a)],
            ["Parent", a.parent_name ? a.parent_name.replace(" (Parent Account)", "") : "None"],
            ["Status", a.status],
            ["Phone", a.phone || "—"],
            ["Contacts", <Contacts key="c" list={a.contacts} />],
            ["Revenue", money(a.lifetime_revenue)],
            ["Outstanding AR", money(a.outstanding_ar)],
            ["Account id", <span key="i" className="text-mut">{a.account_id}</span>],
          ]}
        />
      ))}
    </div>
  );
}

/** Choose which account at an address is the real one. Nothing changes until the reviewer confirms the preview. */
function SurvivorPicker({ ev, busy, onPreview, onSwap }: {
  ev: Evidence;
  busy: boolean;
  onPreview: (loc: string, account: string) => Promise<Preview>;
  onSwap: (loc: string, account: string) => Promise<void>;
}) {
  const [choice, setChoice] = useState<string | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  useEffect(() => { setChoice(null); setPreview(null); }, [ev.loc_key, ev.survivor_id, ev.survivor_overridden]);

  const pick = async (account: string) => {
    if (account === ev.survivor_id) { setChoice(null); setPreview(null); return; }
    setChoice(account);
    setPreview(null);
    setPreview(await onPreview(ev.loc_key!, account));
  };
  const cancel = () => { setChoice(null); setPreview(null); };

  return (
    <div className="mt-5 text-sm">
      <div className="flex flex-wrap items-center gap-3">
        <label className="text-mut" htmlFor="keep">Account to keep</label>
        <select
          id="keep"
          className="max-w-full border border-line bg-card px-2.5 py-1.5 text-ink"
          value={choice ?? ev.survivor_id}
          onChange={(e) => void pick(e.target.value)}
        >
          {ev.cluster!.map((a) => <option key={a.account_id} value={a.account_id}>{a.name} — {a.parent_name}</option>)}
          {ev.survivor_overridden && <option value={DEFAULT_SURVIVOR}>Use the suggested account (clear my choice)</option>}
        </select>
      </div>

      {!choice && (
        <p className="mt-1 text-mut">
          {ev.survivor_overridden ? "You chose this account instead of the suggested one. " : "Every other account at this address becomes its duplicate. "}
          {ev.survivor_overridden && (
            <button className="text-acc underline" onClick={() => void pick(DEFAULT_SURVIVOR)}>Use the suggested one</button>
          )}
        </p>
      )}

      {choice && (
        <div className="mt-3 border-l-2 border-line pl-4">
          {!preview && <p className="text-mut">Checking what would change…</p>}
          {preview && !preview.ok && <p className="text-bad">{preview.message}</p>}
          {preview?.ok && (
            <>
              <p>
                {choice === DEFAULT_SURVIVOR ? "Going back to the suggested account" : "Switching"} would give{" "}
                <b>{preview.after}</b> proposal{preview.after === 1 ? "" : "s"} at this address (now {preview.before}):
              </p>
              <ul className="mt-1 list-disc space-y-0.5 pl-5 text-mut">
                {preview.titles.map((t, i) => <li key={i}>{t}</li>)}
              </ul>
              <div className="mt-3 flex gap-2">
                <button className={`${btnOk} px-4 py-1.5`} disabled={busy} onClick={() => void onSwap(ev.loc_key!, choice)}>Confirm change</button>
                <button className={`${btn} px-4 py-1.5`} onClick={cancel}>Cancel</button>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}

/** Quick phrases to start a reason; the reviewer edits them freely. */
const PHRASES: Record<string, string[]> = {
  create: ["No CRM account exists for this facility", "Different facility from the similar account"],
  rename: ["Website name is the source of truth"],
  reparent: ["Facility now belongs to Bellhaven (takeover)"],
  duplicate: ["Stale duplicate left over from a takeover"],
  fix_address: ["Website address is the source of truth (typo)"],
  stale: ["No longer listed on the website"],
  chow: ["Billing history: keep the old account, create a new one"],
  chow_link: ["Same address as the new owner's account; billing history is preserved"],
  retire: ["Same facility is now under the new owner's account"],
};

function ReasonView({ p, onSave }: { p: Proposal; onSave: (key: string, text: string) => Promise<void> }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(p.reason ?? "");
  useEffect(() => { setEditing(false); setText(p.reason ?? ""); }, [p.key, p.reason]);
  return (
    <Section title="Reason for this decision">
      {!editing ? (
        <p className="text-sm">
          {p.reason ? p.reason : <span className="text-mut">None recorded.</span>}{" "}
          <button className="text-acc underline" onClick={() => setEditing(true)}>{p.reason ? "Edit" : "Add a reason"}</button>
        </p>
      ) : (
        <div className="text-sm">
          <textarea rows={2} value={text} onChange={(e) => setText(e.target.value)}
            className="w-full border border-line bg-card px-2.5 py-1.5 text-ink" />
          <div className="mt-2 flex gap-2">
            <button className={`${btnOk} px-4 py-1.5`} disabled={text.trim().length < MIN_REASON}
              onClick={() => void onSave(p.key, text).then(() => setEditing(false))}>Save</button>
            <button className={`${btn} px-4 py-1.5`} onClick={() => { setEditing(false); setText(p.reason ?? ""); }}>Cancel</button>
          </div>
        </div>
      )}
    </Section>
  );
}

interface DetailProps {
  p: Proposal | null;
  busy: boolean;
  siblings: Proposal[];                                   // every card of the same facility (including this one)
  onSelect: (key: string) => void;
  onGroupAct: (action: "approve" | "reject", groupKey: string, titles: string[]) => void;
  reason: string;                                         // the reason typed so far for this card (or its group)
  onReason: (text: string) => void;
  onSaveReason: (key: string, text: string) => Promise<void>;
  onAct: (action: Action, key: string) => void;
  onPreview: (loc: string, account: string) => Promise<Preview>;
  onSwap: (loc: string, account: string) => Promise<void>;
}

export function Detail({ p, busy, siblings, onSelect, onGroupAct, reason, onReason, onSaveReason, onAct, onPreview, onSwap }: DetailProps) {
  if (!p) return <div className="px-5 py-16 text-center text-mut">Nothing selected.</div>;
  const ev = p.evidence;
  const open: Status[] = ["pending", "failed"];
  const notes = ev.review_notes?.length ? ev.review_notes : p.risk === "review" ? ["A person should confirm this one."] : [];
  const r = p.result;
  const reasonOk = reason.trim().length >= MIN_REASON;
  const canDecide = open.includes(p.status) || p.status === "blocked";
  const decided = ["applied", "rejected", "blocked", "failed"].includes(p.status);
  const matchRows: [string, ReactNode][] = [];
  if (ev.match) {
    matchRows.push(["Result", ev.match.reason]);
    matchRows.push(["Match type", TIER[ev.match.tier] ?? ev.match.tier]);
  }
  if (ev.rejected_candidates?.length) {
    matchRows.push(["Ruled out", <ul key="ro" className="space-y-1">{ev.rejected_candidates.map((c, i) => <li key={i}>{c}</li>)}</ul>]);
  }
  const billingRows: [string, ReactNode][] = ev.billing
    ? [["Lifetime revenue", money(ev.billing.lifetime_revenue)], ["Outstanding AR", money(ev.billing.outstanding_ar)]]
    : [];
  if (ev.billing?.rule) billingRows.push(["Rule applied", ev.billing.rule]);

  return (
    <div className="mx-auto max-w-3xl px-8 pb-24 pt-6">
      <div className="text-sm text-mut">{label(p.type)} · {label(p.status)}</div>
      <h2 className="mt-1 text-xl font-semibold leading-snug">{p.title}</h2>

      {notes.length > 0 && (
        <div className="mt-4 flex gap-3 bg-warnbg px-4 py-3 text-sm">
          <svg className="mt-0.5 h-4 w-4 shrink-0 text-warn" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
            <path d="M3 1.5a.75.75 0 0 1 1.5 0V2h7.3a.5.5 0 0 1 .4.8L10.6 5.5l1.6 2.7a.5.5 0 0 1-.4.8H4.5v6.5a.75.75 0 0 1-1.5 0V1.5Z" />
          </svg>
          <div>
            <div className="font-semibold text-warn">Review needed</div>
            {notes.map((n, i) => <p key={i} className="mt-0.5">{n}</p>)}
          </div>
        </div>
      )}

      {ev.cluster && p.status === "pending" && <SurvivorPicker ev={ev} busy={busy} onPreview={onPreview} onSwap={onSwap} />}

      {siblings.length > 1 && (
        <Section title={`All changes for ${ev.group?.label ?? "this facility"} (${siblings.length})`}>
          <ul className="space-y-1 text-sm">
            {siblings.map((s) => (
              <li key={s.key}>
                <button className={`text-left ${s.key === p.key ? "font-semibold" : "text-acc underline"}`} onClick={() => onSelect(s.key)}>
                  {label(s.type)}: {s.title}
                </button>
                <span className="text-mut"> · {s.status}</span>
              </li>
            ))}
          </ul>
          {(() => {
            const open = siblings.filter((s) => s.status === "pending" || s.status === "failed");
            if (open.length < 2) return null;
            const titles = open.map((s) => s.title);
            const gk = ev.group!.key;
            return (
              <div className="mt-3">
                <div className="flex flex-wrap gap-2">
                  <button className={`${btnOk} px-4 py-1.5`} disabled={busy || !reasonOk} onClick={() => onGroupAct("approve", gk, titles)}>Approve all {open.length}</button>
                  <button className={`${btnNo} px-4 py-1.5`} disabled={busy || !reasonOk} onClick={() => onGroupAct("reject", gk, titles)}>Reject all {open.length}</button>
                </div>
                <p className="mt-2 text-sm text-mut">
                  Applied in a safe order (retire duplicates, correct the account, then move it). It stops at the first problem and leaves the rest pending. Your reason (box at the bottom) is saved on every card.
                </p>
              </div>
            );
          })()}
        </Section>
      )}

      <Section title="Proposed change">
        <Changes changes={p.changes} />
        {ev.info?.map((t, i) => <p key={i} className="mt-2 text-sm text-mut">{t}</p>)}
      </Section>
      {billingRows.length > 0 && <Section title="Billing"><Fields rows={billingRows} /></Section>}
      {(ev.website || !!ev.crm?.length) && <Section title="Records compared"><Records ev={ev} /></Section>}
      {matchRows.length > 0 && <Section title="Matching"><Fields rows={matchRows} /></Section>}

      {r && (r.log || r.reason || r.error) && (
        <p className={`mt-6 text-sm ${p.status === "applied" ? "text-ok" : "text-bad"}`}>
          {r.log?.join("; ")}{r.reason}{r.error}
        </p>
      )}

      {decided && <ReasonView p={p} onSave={onSaveReason} />}

      <footer className="sticky bottom-0 mt-8 border-t border-line bg-bg py-3">
        {canDecide && (
          <div className="mb-3">
            {p.rehearsal && (
              <div className="mb-2 text-sm">
                <span className="text-mut">Rehearsal on the mock: </span>
                <b>{p.rehearsal.decision === "applied" ? "approved" : "rejected"}</b>
                {p.rehearsal.reason && <span className="text-mut"> - {p.rehearsal.reason} </span>}
                {p.rehearsal.reason && (
                  <button type="button" className="text-acc underline" onClick={() => onReason(p.rehearsal!.reason)}>Use this reason</button>
                )}
                {!p.rehearsal.same_writes && (
                  <p className="mt-1 text-warn">This card's writes differ from the rehearsal card. Read it again before deciding.</p>
                )}
              </div>
            )}
            <label htmlFor="reason" className="mb-1 block text-sm font-medium">
              Your reason <span className="font-normal text-mut">(required to approve or reject)</span>
            </label>
            <textarea
              id="reason"
              rows={2}
              value={reason}
              onChange={(e) => onReason(e.target.value)}
              placeholder="Why are you approving or rejecting this?"
              className="w-full border border-line bg-card px-2.5 py-1.5 text-sm text-ink"
            />
            <div className="mt-1 flex flex-wrap gap-1.5">
              {[...(PHRASES[p.type] ?? []), "Not sure it is the same facility", "Leave as it is"].map((t) => (
                <button key={t} type="button" className="border border-line px-2 py-0.5 text-xs text-mut hover:text-ink"
                  onClick={() => onReason(reason.trim() ? `${reason.trim()}. ${t}` : t)}>{t}</button>
              ))}
            </div>
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2.5">
          {open.includes(p.status) && (
            <>
              <button className={`${btnOk} px-5 py-2`} disabled={busy || !reasonOk} onClick={() => onAct("approve", p.key)}>
                {p.status === "failed" ? "Retry" : "Approve"} <Kbd>A</Kbd>
              </button>
              <button className={`${btnNo} px-5 py-2`} disabled={busy || !reasonOk} onClick={() => onAct("reject", p.key)}>
                Reject <Kbd>R</Kbd>
              </button>
            </>
          )}
          {p.status === "blocked" && (
            <button className={`${btnNo} px-5 py-2`} disabled={busy || !reasonOk} onClick={() => onAct("reject", p.key)}>Reject</button>
          )}
          {p.status === "rejected" && (
            <button className={`${btn} px-5 py-2`} disabled={busy} onClick={() => onAct("reopen", p.key)}>Reopen</button>
          )}
          {canDecide && !reasonOk && <span className="text-xs text-mut">Write a reason to enable these buttons.</span>}
          <span className="ml-auto text-xs text-mut"><Kbd>J</Kbd>/<Kbd>K</Kbd> next or previous</span>
        </div>
      </footer>
    </div>
  );
}
