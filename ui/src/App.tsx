import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import { Detail, Row } from "./components";
import { btn, btnNo, btnOk } from "./ui";
import { MIN_REASON, STATUSES, type Action, type Proposal, type Status, type Summary } from "./types";

interface Toast { id: number; msg: string; bad: boolean }

export default function App() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [status, setStatus] = useState<Status>("pending");
  const [type, setType] = useState<string | null>(null);
  const [rows, setRows] = useState<Proposal[]>([]);
  const [sel, setSel] = useState<string | null>(null);
  const [checked, setChecked] = useState<Set<string>>(new Set());
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [busy, setBusy] = useState(false);
  const [drafts, setDrafts] = useState<Record<string, string>>({});      // reason being typed, per proposal
  const [bulkReason, setBulkReason] = useState("");
  const [showSuperseded, setShowSuperseded] = useState(false);   // superseded = replaced by a newer proposal; hidden by default
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));

  const toggleTheme = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    try { localStorage.setItem("theme", next ? "dark" : "light"); } catch { /* private mode: just don't persist */ }
  };

  const toast = useCallback((msg: string, bad = false) => {
    const id = Math.random();
    setToasts((t) => [...t, { id, msg, bad }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), bad ? 7000 : 3800);
  }, []);

  const reload = useCallback(async () => {
    const [s, r] = await Promise.all([api.summary(), api.list(status)]);
    setSummary(s);
    setRows(r);
  }, [status]);

  useEffect(() => { void reload(); setChecked(new Set()); }, [reload]);

  const visible = useMemo(() => (type ? rows.filter((r) => r.type === type) : rows), [rows, type]);
  const typeCounts = useMemo(
    () => rows.reduce<Record<string, number>>((m, r) => ({ ...m, [r.type]: (m[r.type] ?? 0) + 1 }), {}),
    [rows],
  );
  useEffect(() => { if (!visible.some((r) => r.key === sel)) setSel(visible[0]?.key ?? null); }, [visible, sel]);
  useEffect(() => { if (type && !typeCounts[type]) setType(null); }, [typeCounts, type]);

  const current = visible.find((r) => r.key === sel) ?? null;
  const selectable = status === "pending" || status === "failed";
  const live = !!summary && !summary.is_local;

  // Cards of one facility are shown (and can be decided) together.
  const groupOf = (p: Proposal) => p.evidence.group?.key ?? p.key;
  const groups = useMemo(() => {
    const m = new Map<string, { key: string; label: string; items: Proposal[] }>();
    for (const p of visible) {
      const k = groupOf(p);
      if (!m.has(k)) m.set(k, { key: k, label: p.evidence.group?.label ?? p.title, items: [] });
      m.get(k)!.items.push(p);
    }
    return [...m.values()];
  }, [visible]);
  const siblings = current ? rows.filter((r) => groupOf(r) === groupOf(current)) : [];

  const needReason = (text: string) => {
    if (text.trim().length >= MIN_REASON) return false;
    toast(`Add a reason (at least ${MIN_REASON} characters) first.`, true);
    document.getElementById("reason")?.focus();
    return true;
  };

  const act = useCallback(async (action: Action, key: string) => {
    if (busy) return;
    const reason = drafts[key] ?? "";
    if ((action === "approve" || action === "reject") && needReason(reason)) return;
    if (live && action === "approve" && !window.confirm("This writes to the LIVE CRM. Approve?")) return;
    setBusy(true);
    const i = visible.findIndex((r) => r.key === key);
    const next = visible[i + 1]?.key ?? visible[i - 1]?.key ?? null;
    const r = await api.act(action, key, reason.trim());
    toast(r.message, !r.ok);
    if (r.ok) setDrafts((d) => { const n = { ...d }; delete n[key]; return n; });
    if (r.status && r.status !== status) setSel(next);   // the row is leaving this tab: move on
    await reload();
    setBusy(false);
  }, [busy, live, status, visible, reload, toast, drafts]); // eslint-disable-line

  const bulk = async (action: Action) => {
    const keys = [...checked];
    if (!keys.length) return toast("Select at least one proposal first.", true);
    if (bulkReason.trim().length < MIN_REASON) return toast(`Add a reason for the selected proposals (at least ${MIN_REASON} characters).`, true);
    const verb = action === "approve" ? `Approve and WRITE ${keys.length} change(s) to the CRM` : `Reject ${keys.length} proposal(s)`;
    if (!window.confirm(`${verb}?`)) return;
    setBusy(true);
    const res = await api.bulk(action, keys, bulkReason.trim());
    toast(`${res.filter((r) => r.ok).length} of ${res.length} done`, res.some((r) => !r.ok));
    setChecked(new Set());
    setBulkReason("");
    await reload();
    setBusy(false);
  };

  const groupAct = async (action: "approve" | "reject", groupKey: string, titles: string[]) => {
    if (busy) return;
    const reason = current ? (drafts[current.key] ?? "").trim() : "";
    if (needReason(reason)) return;
    const verb = action === "approve"
      ? `Approve and WRITE these ${titles.length} changes${live ? " to the LIVE CRM" : ""}`
      : `Reject these ${titles.length} proposals`;
    if (!window.confirm(`${verb}?\n\n- ${titles.join("\n- ")}`)) return;
    setBusy(true);
    const i = visible.findIndex((r) => groupOf(r) === groupKey);
    const next = visible.find((r, j) => j > i && groupOf(r) !== groupKey)?.key
      ?? [...visible].reverse().find((r) => groupOf(r) !== groupKey)?.key ?? null;
    const r = await api.group(action, groupKey, reason);
    const done = r.results.filter((x) => x.ok).length;
    const failed = r.results.find((x) => !x.ok);
    toast(r.ok
      ? `${done} change${done === 1 ? "" : "s"} ${action === "approve" ? "applied" : "rejected"}.`
      : `${done} done, then stopped: ${failed?.message ?? r.message ?? "see the cards"} ${r.skipped} left pending.`, !r.ok);
    if (r.ok) setSel(next);
    await reload();
    setBusy(false);
  };

  const toggleGroup = (keys: string[]) => setChecked((s) => {
    const n = new Set(s);
    const all = keys.every((k) => n.has(k));
    keys.forEach((k) => (all ? n.delete(k) : n.add(k)));
    return n;
  });

  const saveReason = async (key: string, text: string) => {
    const r = await api.setReason(key, text.trim());
    toast(r.message, !r.ok);
    await reload();
  };

  const swap = async (loc: string, account: string) => {
    setBusy(true);
    const r = await api.survivor(loc, account);
    toast(r.message, !r.ok);
    await reload();
    setBusy(false);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).matches("select,input,textarea") || e.metaKey || e.ctrlKey || e.altKey) return;
      const i = visible.findIndex((r) => r.key === sel);
      if (e.key === "j" || e.key === "ArrowDown") { e.preventDefault(); setSel(visible[Math.min(i + 1, visible.length - 1)]?.key ?? null); }
      else if (e.key === "k" || e.key === "ArrowUp") { e.preventDefault(); setSel(visible[Math.max(i - 1, 0)]?.key ?? null); }
      else if (sel && selectable) {
        if (e.key === "a") void act("approve", sel);
        if (e.key === "r") void act("reject", sel);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [visible, sel, selectable, act]);

  const c = summary?.counts ?? {};
  const decided = (c.applied ?? 0) + (c.rejected ?? 0);
  const total = decided + (c.pending ?? 0) + (c.blocked ?? 0) + (c.failed ?? 0);
  const toggle = (key: string) => setChecked((s) => { const n = new Set(s); if (n.has(key)) n.delete(key); else n.add(key); return n; });
  const allChecked = visible.length > 0 && visible.every((r) => checked.has(r.key));

  return (
    <div className="flex h-full flex-col">
      <header className="border-b border-line bg-card px-5 pt-3">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold">Ownership Sync</h1>
          <span className={` px-2.5 py-0.5 text-[11px] font-bold tracking-wide ${live ? "bg-bad text-white" : "bg-soft text-mut"}`}>
            {summary ? (live ? "LIVE CRM" : "LOCAL MOCK CRM") : "…"}
          </span>
          <span className="text-[12.5px] text-mut">{summary?.operator} · nothing is written until you approve{summary?.rehearsal ? ` · rehearsal hints: ${summary.rehearsal} earlier decisions` : ""}</span>
          <button className={`${btn} ml-auto`} onClick={toggleTheme} aria-label="Toggle light and dark mode">
            {dark ? "☀ Light" : "☾ Dark"}
          </button>
        </div>
        <div className="my-2 flex items-center gap-2.5 text-[12.5px] text-mut">
          <div className="h-1.5 max-w-[340px] flex-1 overflow-hidden bg-soft">
            <i className="block h-full bg-ok transition-[width] duration-300" style={{ width: `${total ? Math.round((100 * decided) / total) : 0}%` }} />
          </div>
          <span>{decided} of {total} decided</span>
        </div>
        <nav className="flex gap-0.5 overflow-x-auto">
          {STATUSES.filter((s) => s !== "superseded" || showSuperseded || status === "superseded").map((s) => (
            <button key={s} onClick={() => { setStatus(s); setType(null); }}
              className={`cursor-pointer whitespace-nowrap border-b-2 px-3 py-2 font-medium capitalize ${
                s === status ? "border-acc text-ink" : "border-transparent text-mut hover:text-ink"}`}>
              {s}<span className="ml-1.5 bg-soft px-2 text-xs font-normal">{c[s] ?? 0}</span>
            </button>
          ))}
          {(c.superseded ?? 0) > 0 && (
            <button className="ml-auto cursor-pointer self-center whitespace-nowrap px-3 text-xs text-mut hover:text-ink"
              onClick={() => { setShowSuperseded(!showSuperseded); if (showSuperseded && status === "superseded") setStatus("pending"); }}>
              {showSuperseded ? "Hide replaced proposals" : `Show replaced proposals (${c.superseded})`}
            </button>
          )}
        </nav>
      </header>

      <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-line px-5 py-2.5">
        <div className="flex flex-wrap gap-1.5">
          <button onClick={() => setType(null)}
            className={`cursor-pointer border px-3 py-0.5 text-[12.5px] ${!type ? "border-ink bg-ink text-bg" : "border-line bg-card"}`}>
            All <small className="opacity-65">{rows.length}</small>
          </button>
          {Object.keys(typeCounts).sort().map((t) => (
            <button key={t} data-type={t} onClick={() => setType(t)}
              className={`cursor-pointer border px-3 py-0.5 text-[12.5px] ${
                type === t ? "border-ink bg-ink text-bg" : "border-line border-l-[3px] border-l-(--tc) bg-card"}`}>
              {t} <small className="opacity-65">{typeCounts[t]}</small>
            </button>
          ))}
        </div>
        {selectable && visible.length > 0 && (
          <div className="flex items-center gap-2">
            <label className="flex items-center gap-1.5 text-mut">
              <input type="checkbox" checked={allChecked}
                onChange={() => setChecked(allChecked ? new Set() : new Set(visible.map((r) => r.key)))} />
              {checked.size ? `${checked.size} selected` : "Select all"}
            </label>
            <input value={bulkReason} onChange={(e) => setBulkReason(e.target.value)} placeholder="Reason for all selected"
              className="w-56 border border-line bg-card px-2.5 py-1.5 text-sm text-ink" />
            <button className={btnNo} disabled={busy || !checked.size || bulkReason.trim().length < MIN_REASON} onClick={() => void bulk("reject")}>Reject</button>
            <button className={btnOk} disabled={busy || !checked.size || bulkReason.trim().length < MIN_REASON} onClick={() => void bulk("approve")}>Approve</button>
          </div>
        )}
      </div>

      <main className="grid min-h-0 flex-1 grid-cols-1 grid-rows-[minmax(160px,38%)_1fr] md:grid-cols-[minmax(300px,420px)_1fr] md:grid-rows-1">
        <aside className="overflow-y-auto border-b border-line bg-card md:border-b-0 md:border-r">
          {visible.length === 0 && (
            <div className="px-5 py-16 text-center text-mut">
              <b className="mb-1.5 block text-3xl">{status === "pending" ? "✓" : "·"}</b>
              {status === "pending" ? "Nothing left to review." : `No ${status} proposals.`}
            </div>
          )}
          {groups.map((g) => (
            <div key={g.key}>
              {g.items.length > 1 && (
                <div className="flex items-center gap-2 border-b border-line bg-soft px-3.5 py-2 text-[13px]">
                  {selectable && (
                    <input type="checkbox" checked={g.items.every((p) => checked.has(p.key))}
                      onChange={() => toggleGroup(g.items.map((p) => p.key))} />
                  )}
                  <span className="font-semibold">{g.label}</span>
                  <span className="text-mut">· {g.items.length} changes</span>
                </div>
              )}
              {g.items.map((p) => (
                <Row key={p.key} p={p} selected={p.key === sel} selectable={selectable}
                  checked={checked.has(p.key)} onSelect={() => setSel(p.key)} onCheck={() => toggle(p.key)} />
              ))}
            </div>
          ))}
        </aside>
        <section className="overflow-y-auto">
          <Detail p={current} busy={busy} siblings={siblings} onSelect={setSel}
            reason={current ? drafts[current.key] ?? "" : ""}
            onReason={(s) => current && setDrafts((d) => ({ ...d, [current.key]: s }))}
            onSaveReason={saveReason}
            onGroupAct={(a, k, t) => void groupAct(a, k, t)}
            onAct={(a, k) => void act(a, k)} onPreview={api.previewSurvivor} onSwap={swap} />
        </section>
      </main>

      <div className="fixed bottom-4 right-4 z-30 flex max-w-[min(430px,92vw)] flex-col gap-2">
        {toasts.map((t) => (
          <div key={t.id} style={{ animation: "toast-in .2s" }}
            className={` px-3.5 py-2.5 text-[13px] shadow-xl ${t.bad ? "bg-bad text-white" : "bg-ink text-bg"}`}>
            {t.msg}
          </div>
        ))}
      </div>
    </div>
  );
}
