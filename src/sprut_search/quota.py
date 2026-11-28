"""Cross-process rolling-hour admission for anonymous OpenAIRE requests."""
import os
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path


_HOUR_NS = 3600 * 1_000_000_000
_ATTEMPTS_PER_HOUR = 60


class LimitReached(Exception):
    """Safe reason for declining an HTTP attempt."""


def _database_path():
    if sys.platform == "darwin":
        root = Path.home() / "Library" / "Caches"
    elif sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "")
        root = Path(local) if os.path.isabs(local) else Path.home() / "AppData" / "Local"
    else:
        xdg = os.environ.get("XDG_CACHE_HOME", "")
        root = Path(xdg) if os.path.isabs(xdg) else Path.home() / ".cache"
    return root / "sprut-search" / "openaire-quota.sqlite3"


def reserve(host):
    """Commit one attempt before sending it. A failed HTTP request still counts."""
    if not isinstance(host, str) or host.lower().removesuffix(".") != "api.openaire.eu":
        return
    try:
        path = _database_path()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=2, isolation_level=None)) as db:
            db.execute("BEGIN IMMEDIATE")
            now = time.time_ns()
            db.execute("CREATE TABLE IF NOT EXISTS attempts (at_ns INTEGER NOT NULL)")
            db.execute("DELETE FROM attempts WHERE at_ns <= ?", (now - _HOUR_NS,))
            if db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] >= _ATTEMPTS_PER_HOUR:
                raise LimitReached("local_hourly_limit")
            db.execute("INSERT INTO attempts (at_ns) VALUES (?)", (now,))
            db.execute("COMMIT")
    except (OSError, sqlite3.Error, RuntimeError):
        # Path.home() can raise RuntimeError if the OS user has no home directory.
        raise LimitReached("quota_store_unavailable") from None
