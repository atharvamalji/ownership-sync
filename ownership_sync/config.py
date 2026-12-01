"""Environment + shared settings. Defaults point at the LOCAL MOCK CRM (safe)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv():
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()
# 127.0.0.1, not "localhost": on Windows "localhost" tries IPv6 first, the mock only listens on IPv4, and every request
# then waits ~2 s before falling back (an approve made 2-5 requests = 4-10 s).
CRM_BASE = os.environ.get("CRM_BASE", "http://127.0.0.1:4010/api/v1").rstrip("/")
CRM_TOKEN = os.environ.get("CRM_TOKEN", "local-test-token")
IS_LOCAL_CRM = "localhost" in CRM_BASE or "127.0.0.1" in CRM_BASE


def default_db_path(operator_key: str) -> Path:
    """Separate decision DBs for mock vs live so decisions never leak between them."""
    return ROOT / "data" / f"{operator_key}-{'mock' if IS_LOCAL_CRM else 'live'}.db"
