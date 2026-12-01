"""Start the review app:  py review.py   ->  http://127.0.0.1:5000"""
import argparse

from ownership_sync.web.app import create_app

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", default="bellhaven")
    ap.add_argument("--db")
    ap.add_argument("--port", type=int, default=5000)
    a = ap.parse_args()
    create_app(a.operator, a.db).run(host="127.0.0.1", port=a.port)
