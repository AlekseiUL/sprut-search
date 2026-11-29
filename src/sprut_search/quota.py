"""Coordinate provider request limits across CLI and MCP processes on this host."""
import os
import sqlite3
import sys
import time
from contextlib import closing, contextmanager
from pathlib import Path


_HOUR_NS = 3600 * 1_000_000_000
_ATTEMPTS_PER_HOUR = 60
_ARXIV_INTERVAL = 3.1


class LimitReached(Exception):
    """Safe reason for declining an HTTP attempt."""


class SlotTimeout(Exception):
    """The provider's next request cannot start within the current search budget."""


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


@contextmanager
def connection_slot(host, deadline):
    """Serialize arXiv requests, including retries, until the response is closed."""
    if host != "export.arxiv.org":
        yield
        return
    wait = deadline - time.monotonic() - _ARXIV_INTERVAL
    if wait <= 0:
        raise SlotTimeout
    db = None
    try:
        try:
            path = _database_path().with_name("arxiv-connection.sqlite3")
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            db = sqlite3.connect(path, timeout=wait, isolation_level=None)
            # This database serves only as a process lock. SQLite releases the
            # writer slot even if the client is killed in the middle of a read.
            db.execute("BEGIN IMMEDIATE")
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            if isinstance(exc, sqlite3.OperationalError) and str(exc) == "database is locked":
                raise SlotTimeout from None
            raise LimitReached("quota_store_unavailable") from None
        if time.monotonic() + _ARXIV_INTERVAL >= deadline:
            raise SlotTimeout
        # Wait after acquiring the slot so a previous client's early exit or
        # crash cannot skip the minimum gap. No request text is stored.
        time.sleep(_ARXIV_INTERVAL)
        yield
    finally:
        if db is not None:
            db.close()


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
