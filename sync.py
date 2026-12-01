"""Daily job: scrape the website, compare with the CRM, record NEW proposals. Never writes to the CRM.

  py sync.py                      # run against whatever CRM_BASE points at (default: local mock)
  py sync.py --dry-run            # print proposals, store nothing
  py sync.py --operator bellhaven --db path/to.db
"""
import argparse
import importlib
import json
import sys

from ownership_sync import config, pipeline
from ownership_sync.crm import Crm
from ownership_sync.store import Store


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", default="bellhaven")
    ap.add_argument("--db")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--dump-locations", help="also save scraped locations to this JSON file")
    args = ap.parse_args()

    op = importlib.import_module(f"operators.{args.operator}")
    crm = Crm()
    print(f"CRM: {config.CRM_BASE} ({'LOCAL MOCK' if config.IS_LOCAL_CRM else 'LIVE'})")
    locations = importlib.import_module(op.SCRAPER).scrape(op)
    if args.dump_locations:
        json.dump([l.to_dict() for l in locations], open(args.dump_locations, "w"), indent=1)
    if args.dry_run:
        db = args.db or config.default_db_path(op.KEY)
        proposals = pipeline.dry_run(op, crm, Store(db), locations)
        for p in proposals:
            print(f"[{p.risk:6}] {p.type:11} {p.title}")
        print(f"{len(locations)} locations, {len(proposals)} proposals (dry run, nothing stored)")
        return
    db = args.db or config.default_db_path(op.KEY)
    summary = pipeline.run(op, crm, Store(db), locations)
    print(json.dumps(summary, indent=1))
    print(f"decision DB: {db}")


if __name__ == "__main__":
    sys.exit(main())
