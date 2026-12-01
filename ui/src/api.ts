// Thin wrapper over the Flask JSON API. Every write goes through POST endpoints that require a human click.
import type { Action, ActResult, GroupResult, Preview, Proposal, Status, Summary } from "./types";

async function json<T>(url: string, opts?: RequestInit): Promise<T> {
  const r = await fetch(url, opts);
  return r.json() as Promise<T>;
}
const post = <T,>(url: string, body: unknown = {}) =>
  json<T>(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  summary: () => json<Summary>("/api/summary"),
  list: (status: Status) => json<Proposal[]>(`/api/proposals?status=${status}`),
  act: (action: Action, key: string, reason = "") => post<ActResult>(`/api/${action}/${key}`, { reason }),
  setReason: (key: string, reason: string) => post<ActResult>(`/api/reason/${key}`, { reason }),
  bulk: (action: Action, keys: string[], reason = "") => post<ActResult[]>("/api/bulk", { action, keys, reason }),
  group: (action: "approve" | "reject", group_key: string, reason = "") =>
    post<GroupResult>(`/api/group/${action}`, { group_key, reason }),
  survivor: (loc_key: string, account_id: string) => post<ActResult>("/api/survivor", { loc_key, account_id }),
  previewSurvivor: (loc_key: string, account_id: string) => post<Preview>("/api/survivor/preview", { loc_key, account_id }),
};
