"""Operation registry and bounded access to specialist public records."""
from datetime import datetime, timezone
from contextvars import ContextVar
import re
from urllib.parse import urlsplit
from xml.etree.ElementTree import ParseError

from . import __version__, catalog_routing, privacy, source_http
from .cancel import checkpoint
from .world_bank import Clarification

local_display = ContextVar("sprut_local_display", default=False)


def families():
    from . import catalog_core, catalog_life, catalog_literature, catalog_public, catalog_statistics
    return catalog_core, catalog_literature, catalog_statistics, catalog_public, catalog_life


def entries():
    directory = {key: entry for family in families() for key, entry in family.ENTRIES.items()}
    # OAI-PMH is another operation on the Zenodo repository.
    oai = directory.pop("zenodo_oai", None)
    if oai and "zenodo" in directory:
        record = directory["zenodo"]
        op = next(iter(oai["operations"].values()))
        directory["zenodo"] = dict(record, operations={**record["operations"], "oai_record":
            dict(op, docs_url=oai["docs_url"], terms_url=oai["terms_url"])})
    return directory


PRIORITY = ("verified_default", "verified_opt_in", "implemented_unverified", "pending", "manual_only", "blocked")


def status(entry):
    states = {op["status"] for op in entry["operations"].values()}
    return next(s for s in PRIORITY if s in states)


def source_id(name, directory):
    if not isinstance(name, str):
        return None
    if name in directory:
        return name
    def normal(s):
        return re.sub(r"[\W_]+", "", s.casefold())
    wanted = normal(name)
    matches = [key for key, entry in directory.items()
               if wanted and any(normal(v) == wanted for v in [key, entry["name"], *entry.get("aliases", ())])]
    return matches[0] if len(matches) == 1 else None


@source_http.bounded_run
def lookup(source, method, value="", *, profile="free-only", limit=3, dry_run=False):
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    directory = entries()
    source = source_id(source, directory) or source
    report = dict(schema_version="1", version=__version__, operation="catalog", source=source, method=method,
                  checked_at=stamp, profile=profile, status="invalid_input", records=[], coverage=[],
                  claims=[], evidence=[], gaps=[])
    adapter, action = source, method
    if source == "zenodo" and method == "oai_record":
        adapter, action = "zenodo_oai", "resolve"
    family = next((f for f in families() if isinstance(adapter, str) and adapter in f.ENTRIES), None)
    if family is None or not isinstance(action, str) or action not in family.ENTRIES[adapter]["operations"]:
        report["gaps"].append("Unknown source or operation. Use sources to see the supported names.")
        return report
    if (not isinstance(value, str) or len(value) > 1500 or type(limit) != int or not 1 <= limit <= 10
            or profile not in ("offline", "free-only")):
        report["gaps"].append("Expected a public value up to 1500 characters and a limit of 1–10.")
        return report
    entry = family.ENTRIES[adapter]
    op = entry["operations"][action]
    report["source_url"] = entry["docs_url"]
    state = op["status"]
    called = False
    attempted_urls = []

    def get(url, *, headers=None):
        nonlocal called
        checkpoint()
        # Never expose contact information or key-bearing query strings in reports.
        attempted_urls.append(urlsplit(url).hostname)
        try:
            result = source_http.fetch(source, url, prefixes=family.BASES[adapter], headers=headers)
        except source_http.SourceError as exc:
            if exc.code not in ("blocked_endpoint", "budget_exhausted", "time_budget_exhausted", "cooldown", "local_hourly_limit",
                                "quota_store_unavailable"):
                called = True
            raise
        called = True
        return result

    reason = None
    attempts_before = source_http.attempts()
    if op.get("delivery") == "local_display_only" and not local_display.get():
        reason = "local_display_only"
        report["status"] = "not_called"
        report["gaps"].append("This restricted operation requires an eligible user in an interactive local terminal without export or redirection.")
    elif "://" in value[:12] and "@" in value.partition("://")[2].partition("/")[0]:
        reason = "invalid_input"
        report["gaps"].append("Use a public URL without embedded credentials.")
    elif profile != "offline" and privacy.private_input(value):
        report.update(status="needs_clarification", clarification=privacy.clarify(value))
        reason = "private_input"
    elif profile == "offline" or privacy.requires_offline(value) or dry_run or state in ("manual_only", "blocked", "pending"):
        reason = "offline" if profile == "offline" or privacy.requires_offline(value) else "dry_run" if dry_run else state
        report["status"] = "not_called"
        report["gaps"].append(op["note"] if reason == state else reason)
        if reason == "manual_only":
            report["source_url"] = catalog_routing.manual_url(source, value) or entry["docs_url"]
    else:
        try:
            rows = family.execute(adapter, action, value.strip(), limit, get)
            projected = []
            allowed = {"id", "title", "kind", "url", *op["fields"]}
            for candidate in rows[:limit]:
                row = {name: v for name, v in candidate.items() if name in allowed}
                if not all(row.get(k) for k in ("id", "title", "url", "kind")):
                    raise source_http.SourceError(source, "invalid_response")
                if urlsplit(row["url"]).scheme not in ("http", "https"):
                    raise source_http.SourceError(source, "invalid_response")
                if row.get("text") and not (row.get("locator") and row.get("license_url") and row.get("attribution")):
                    raise source_http.SourceError(source, "rights_unknown")
                row["provider"] = source
                row["record_id"] = f"{source}:{row['id']}"
                origin = row.get("source_url") or row["url"]
                row["origins"] = [dict(provider=source, url=origin)]
                row["read_scope"] = ("licensed_passage" if row.get("text") else
                                     "structured_observation" if row["kind"] in ("observation", "event")
                                     and row.get("value") is not None else "metadata")
                row["attribution"] = row.get("attribution") or entry["owner"]
                row["provenance"] = dict(source=source, operation=method, url=origin, checked_at=stamp)
                projected.append(row)
            report["records"] = projected
            report["status"] = "ok" if report["records"] else "empty"
        except Clarification as exc:
            reason = "ambiguous_event"
            report.update(status="needs_clarification", clarification=str(exc))
        except source_http.SourceError as exc:
            reason = exc.code
            report["status"] = "source_error" if called else "not_called"
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, ParseError, OverflowError, RecursionError) as exc:
            called = called or source_http.attempts() > attempts_before
            reason = "invalid_response" if called else "invalid_input"
            report["status"] = "source_error" if called else "invalid_input"
            if isinstance(exc, ValueError) and not called:
                # Only adapter-authored format messages are suitable for display. The
                # registry supplies an example without echoing parser exceptions.
                report["gaps"].append("Expected an input like " + str(op["example"]))
        if reason:
            report["gaps"].append(reason)
        if source_http.attempts() > attempts_before:
            called = True
            if report["status"] == "not_called":
                report["status"] = "source_error"
            attempted_urls = source_http.requested_hosts()[attempts_before:]
    if op.get("delivery"):
        report["delivery"] = op["delivery"]
    report["coverage"].append(dict(provider=source, operation=method, status=report["status"], called=called,
                                   n_received=len(report["records"]), reason=reason, checked_at=stamp,
                                   hosts=list(dict.fromkeys(attempted_urls))))
    return report
