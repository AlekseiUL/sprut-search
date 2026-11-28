"""An explicitly enabled, local shelf of bibliographic facts. No query or text cache."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .records import bib, identities

MAX_OFFLINE_ROWS = 2000


def connect(path, *, readonly=False):
    path = Path(path).expanduser().resolve()
    kwargs = {"uri": True} if readonly else {}
    return sqlite3.connect(path.as_uri() + "?mode=ro" if readonly else path, timeout=3, **kwargs)


def save(path, rows, timestamp):
    with closing(connect(path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS sprut_bibliography (
            provider TEXT, key TEXT, doi TEXT, pmid TEXT, pmcid TEXT, eric TEXT,
            payload TEXT NOT NULL, seen_at TEXT NOT NULL, PRIMARY KEY (provider,key))""")
        for raw in rows:
            row = bib(raw)
            if not identities(row):
                continue
            key = row.get("doi") or row.get("pmcid") or row.get("pmid") or row.get("eric") or row["native_id"]
            db.execute("INSERT OR REPLACE INTO sprut_bibliography VALUES(?,?,?,?,?,?,?,?)",
                       (row["provider"], key, row.get("doi"), row.get("pmid"), row.get("pmcid"), row.get("eric"),
                        json.dumps(row, ensure_ascii=False), timestamp))


def read(path, identifier=None):
    if not path or not Path(path).expanduser().is_file():
        return [], None, False
    with closing(connect(path, readonly=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sprut_bibliography'").fetchone():
            return [], None, False
        where, params = "", []
        if identifier:
            field, value = identifier
            if field not in ("doi", "pmid", "pmcid", "eric"):
                raise ValueError("Unknown identifier type")
            where, params = " WHERE " + field + "=?", [value]
        sql = "SELECT payload,seen_at FROM sprut_bibliography" + where
        rows = db.execute(sql + " ORDER BY seen_at DESC, provider,key LIMIT ?", (*params, MAX_OFFLINE_ROWS + 1)).fetchall()
    return [json.loads(r[0]) for r in rows[:MAX_OFFLINE_ROWS]], rows[0][1] if rows else None, len(rows) > MAX_OFFLINE_ROWS
