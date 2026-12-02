"""Review UI. The only way a proposal reaches the CRM: a human clicks Approve (or bulk-approves)."""
import importlib
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_from_directory

from .. import apply as applier
from .. import config, pipeline
from ..crm import Crm
from ..rehearsal import Rehearsal
from ..store import Store

DIST = Path(__file__).resolve().parents[2] / "ui" / "dist"      # built React app (npm run build in ui/)
MIN_REASON = 4                                                   # characters; a real sentence is better
STATUSES = ["pending", "applied", "rejected", "blocked", "failed", "superseded"]


def create_app(operator_key="bellhaven", db_path=None, crm=None, rehearsal=None):
    app = Flask(__name__, static_folder=str(DIST), static_url_path="/static-ui")
    operator = importlib.import_module(f"operators.{operator_key}")      # fail fast on a bad operator
    store = Store(db_path or config.default_db_path(operator_key))
    crm = crm or Crm()
    rehearsal = rehearsal or Rehearsal()          # empty unless review.py loads the mock run's decisions

    @app.get("/")
    def spa():
        if (DIST / "index.html").exists():
            return send_from_directory(DIST, "index.html")
        return ("React UI not built. Run: cd ui && npm install && npm run build  (or open /classic)", 503)

    @app.get("/assets/<path:name>")
    def assets(name):
        return send_from_directory(DIST / "assets", name)

    @app.get("/api/summary")
    def summary():
        return jsonify(counts=store.counts(), crm_base=config.CRM_BASE, is_local=config.IS_LOCAL_CRM,
                       operator=operator.NAME, rehearsal=len(rehearsal))

    @app.get("/api/proposals")
    def proposals():
        return jsonify(rehearsal.attach(store.list(status=request.args.get("status") or None)))

    @app.get("/classic")
    def index():
        status = request.args.get("status", "pending")
        typ = request.args.get("type") or None
        rows = store.list(status=status, type=typ)
        all_rows = store.list()
        type_counts = {}
        for r in all_rows:
            if r["status"] == status:
                type_counts[r["type"]] = type_counts.get(r["type"], 0) + 1
        types = sorted({r["type"] for r in all_rows})
        return render_template("index.html", rows=rows, status=status, type=typ, types=types, statuses=STATUSES,
                               counts=store.counts(), type_counts=type_counts, crm_base=config.CRM_BASE, is_local=config.IS_LOCAL_CRM)

    def _reason(j):
        return ((j or {}).get("reason") or "").strip()

    def _need_reason(action, reason):
        """Message if a reason is required for this action but missing/too short, else None."""
        if action in ("approve", "reject") and len(reason) < MIN_REASON:
            return f"Add a reason (at least {MIN_REASON} characters) before you {action}."
        return None

    def _act(key, action, reason=""):
        p = store.get(key)
        if p is None:
            return {"key": key, "ok": False, "message": "unknown proposal"}
        missing = _need_reason(action, reason)
        if missing:
            return {"key": key, "ok": False, "message": missing}
        if action in ("approve", "reject") and p["status"] in ("pending", "failed", "blocked"):
            store.set_reason(key, reason)                   # recorded even if the write is then blocked
        if action == "approve":
            if p["status"] not in ("pending", "failed"):
                return {"key": key, "ok": False, "message": f"already {p['status']}"}
            status, result = applier.apply(p, crm, store)
            msg = {"applied": "Applied to CRM: " + "; ".join(result.get("log", [])),
                   "blocked": "Blocked (nothing written): " + result.get("reason", ""),
                   "failed": "Failed: " + result.get("error", "")}[status]
            return {"key": key, "ok": status == "applied", "status": status, "message": msg}
        if action == "reject":
            if p["status"] not in ("pending", "failed", "blocked"):
                return {"key": key, "ok": False, "message": f"already {p['status']}"}
            applier.reject(key, store)
            return {"key": key, "ok": True, "status": "rejected", "message": "Rejected - will not be proposed again."}
        if action == "reopen":
            if p["status"] != "rejected":
                return {"key": key, "ok": False, "message": "only rejected proposals can be reopened"}
            store.set_status(key, "pending")
            return {"key": key, "ok": True, "status": "pending", "message": "Reopened."}
        return {"key": key, "ok": False, "message": "bad action"}

    @app.post("/api/<action>/<key>")
    def one(action, key):
        reason = _reason(request.get_json(silent=True))
        res = _act(key, action, reason)
        return jsonify(res), (422 if _need_reason(action, reason) else 200)

    @app.post("/api/reason/<key>")
    def set_reason(key):
        """Record or correct the reason on an already-decided proposal (the decision itself never changes)."""
        p = store.get(key)
        reason = _reason(request.get_json(silent=True))
        if p is None:
            return jsonify(ok=False, message="unknown proposal"), 404
        if p["status"] not in ("applied", "rejected", "blocked", "failed"):
            return jsonify(ok=False, message="Only decided proposals can have their reason edited here."), 409
        missing = _need_reason("approve", reason)
        if missing:
            return jsonify(ok=False, message=missing.replace("before you approve.", "to save.")), 422
        store.set_reason(key, reason)
        return jsonify(ok=True, message="Reason saved.")

    @app.get("/api/export")
    def export():
        """Every decision with its reason, as JSON (also written to Markdown by export_decisions.py)."""
        return jsonify([{"key": r["key"], "type": r["type"], "title": r["title"], "status": r["status"],
                         "reason": r.get("reason") or "", "decided_at": r["decided_at"]} for r in store.decisions()])

    @app.get("/api/counts")
    def counts():
        return jsonify(store.counts())

    @app.post("/api/survivor")
    def survivor():
        """Reviewer picks which account at an address is the real one; the rest become its duplicates."""
        j = request.get_json(force=True)
        rows = store.by_loc(j.get("loc_key"))
        if not rows:
            return jsonify(ok=False, message="unknown location"), 404
        if any(r["status"] in ("applied", "failed") for r in rows):
            return jsonify(ok=False, message="Some changes for this address were already written to the CRM, "
                                              "so the survivor can no longer be swapped."), 409
        cluster = {a["account_id"] for r in rows for a in (r["evidence"].get("cluster") or [])}
        if j.get("account_id") == pipeline.DEFAULT:
            store.clear_override(j["loc_key"])
        elif j.get("account_id") in cluster:
            store.set_override(j["loc_key"], j["account_id"])
        else:
            return jsonify(ok=False, message="That account is not at this address."), 422
        summary = pipeline.regenerate(operator, crm, store)
        return jsonify(ok=True, message=f"Survivor changed - {summary['new']} new proposal(s), "
                                        f"{summary['superseded']} replaced.", counts=store.counts())

    @app.post("/api/survivor/preview")
    def survivor_preview():
        """What a survivor choice would do, without doing it (the UI shows this before the reviewer confirms)."""
        j = request.get_json(force=True)
        rows = store.by_loc(j.get("loc_key"))
        cluster = {a["account_id"] for r in rows for a in (r["evidence"].get("cluster") or [])}
        if not rows or (j.get("account_id") != pipeline.DEFAULT and j.get("account_id") not in cluster):
            return jsonify(ok=False, message="Unknown address or account."), 422
        return jsonify(ok=True, **pipeline.preview_survivor(operator, crm, store, j["loc_key"], j["account_id"]))

    # Order that keeps a facility consistent: retire strays first, then correct the survivor, then add/flag.
    GROUP_ORDER = ["duplicate", "fix_address", "rename", "reparent", "chow", "create", "stale", "chow_link", "retire", "reactivate"]

    @app.post("/api/group/<action>")
    def group_action(action):
        """Approve or reject all open cards of one facility. Approving stops at the first card that does not apply."""
        if action not in ("approve", "reject"):
            return jsonify(ok=False, message="bad action"), 400
        j = request.get_json(force=True)
        reason = _reason(j)
        missing = _need_reason(action, reason)
        if missing:
            return jsonify(ok=False, message=missing, results=[], skipped=0), 422
        rows = [r for r in store.by_group(j.get("group_key")) if r["status"] in ("pending", "failed")]
        if not rows:
            return jsonify(ok=False, message="No open proposals for that facility.", results=[], skipped=0), 404
        rows.sort(key=lambda r: GROUP_ORDER.index(r["type"]) if r["type"] in GROUP_ORDER else len(GROUP_ORDER))
        results = []
        for r in rows:
            res = _act(r["key"], action, reason)
            results.append({**res, "title": r["title"]})
            if action == "approve" and not res.get("ok"):
                break
        skipped = len(rows) - len(results)
        return jsonify(ok=skipped == 0 and all(x["ok"] for x in results), results=results, skipped=skipped)

    @app.post("/api/bulk")
    def bulk():
        j = request.get_json(force=True)
        reason = _reason(j)
        missing = _need_reason(j["action"], reason)
        if missing:
            return jsonify([{"key": k, "ok": False, "message": missing} for k in j["keys"]]), 422
        return jsonify([_act(k, j["action"], reason) for k in j["keys"]])

    return app
