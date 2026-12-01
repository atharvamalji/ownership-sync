"""Test helpers: an in-process mock CRM on its own port + fixtures."""
import importlib.util
import json
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from ownership_sync.crm import Crm
from ownership_sync.models import Location

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("mock_server", ROOT / "local-crm" / "mock_server.py")
mock = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mock)


def start_mock(port=4011):
    srv = ThreadingHTTPServer(("127.0.0.1", port), mock.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, Crm(f"http://127.0.0.1:{port}/api/v1", mock.TOKEN)


def locations():
    return [Location(**d) for d in json.loads((ROOT / "tests" / "fixtures" / "locations.json").read_text())]


def snapshot_accounts():
    return json.loads((ROOT / "local-crm" / "snapshot.json").read_text())["accounts"]


def snapshot_contacts():
    return json.loads((ROOT / "local-crm" / "snapshot.json").read_text())["contacts"]
