"""Reuse unsuccessful public claim checks in the current Engine only."""
from collections import OrderedDict
from copy import deepcopy
import hashlib
import json
import re
from threading import RLock
import uuid

from .cancel import checkpoint


_ACCESS_GAPS = {
    "archive_copy_unavailable", "licensed_text_unavailable", "check_record_and_editorial_notices", "editorial_notice",
}
_READER_GAPS = {
    "rights_unknown", "attribution_unavailable", "full_text_unavailable", "fulltext_unavailable", "editorial_notice",
}


def _source_gap(report):
    # A timeout or skipped route says nothing about access for a different assertion.
    return report.get("reason") in _ACCESS_GAPS and bool(report["coverage"]) and all(
        row["status"] in {"ok", "empty"} or (
            row["operation"] == "read_passages" and row["status"] == "source_error" and row["reason"] in _READER_GAPS)
        for row in report["coverage"])


def _replay(report, scope, question, checked_locator, requested_locator):
    if scope != "claim":
        # A different assertion or location has no scientific result of its own.
        fields = ("schema_version", "version", "operation", "profile", "doi", "checked_at", "status", "reason",
                  "coverage", "records", "gaps", "plan", "counts")
        result = {key: deepcopy(report[key]) for key in fields if key in report}
        result.update(question=question.strip(), run_id=uuid.uuid4().hex, clarification=None,
                      claims=[], evidence=[], verdict="insufficient")
        result["plan"]["language"] = "ru" if re.search("[а-яё]", question, re.I) else "en"
        if "counts" in result:
            result["counts"]["passages_used"] = 0
        if scope == "location":
            result.update(reason="new_location_needed", gaps=[
                "No new article location was checked. Supply a precise coordinate in the accessible text."])
    else:
        result = deepcopy(report)
    result["http_requests"] = 0
    result["retry"] = dict(suppressed=True, scope=scope, previous_run_id=report["run_id"],
                           previous_http_requests=report["http_requests"], coverage_from_previous_run=True,
                           previous_reason=report["reason"], checked_locator=checked_locator,
                           requested_locator=requested_locator)
    return result


class ClaimRetryHistory:
    """At most 32 checks and their source coordinates, with no disk or process-global state."""

    def __init__(self):
        self._checks = OrderedDict()
        self._lock = RLock()

    def check(self, doi, question, locator, fetch):
        key = (doi, " ".join(question.split()), locator)
        with self._lock:
            checkpoint()
            if key in self._checks:
                self._checks.move_to_end(key)
                report, _ = self._checks[key]
                return _replay(report, "claim", question, locator, locator)
            for previous, (report, locations) in reversed(self._checks.items()):
                if previous[0] != doi:
                    continue
                if _source_gap(report):
                    return _replay(report, "source_access", question, previous[2], locator)
                if previous[1] == key[1]:
                    # Any actual coordinate in the article can narrow the check, even
                    # when it came from an external JATS copy instead of a displayed lead.
                    if not locator or (locations is not None and locator not in locations):
                        return _replay(report, "location", question, previous[2], locator)
                    break
            result = fetch()
            locations = result.pop("_article_locations", None)
            if result.get("verdict") == "insufficient" and result["status"] == "partial" and result.get("reason"):
                if _source_gap(result):
                    # A fresh editorial notice or loss of access supersedes old reading leads.
                    for previous in list(self._checks):
                        if previous[0] == doi:
                            del self._checks[previous]
                self._checks[key] = (deepcopy(result), locations)
                if len(self._checks) > 32:
                    self._checks.popitem(last=False)
            elif result.get("verdict") in {"supports", "contradicts"}:
                for previous in list(self._checks):
                    if previous[:2] == key[:2]:
                        del self._checks[previous]
            return result

    def observe_text(self, report, doi, passages):
        """Fresh access or a changed primary passage can supersede a failed lookup."""
        if not doi or not passages:
            return
        with self._lock:
            checking = report["operation"] == "verify_claim"
            if not checking and not any(key[0] == doi for key in self._checks):
                return
            locations = {p["locator"]: hashlib.sha256(json.dumps(p, sort_keys=True).encode()).digest()
                         for p in passages if isinstance(p.get("locator"), str)}
            for key, (_, old_locations) in list(self._checks.items()):
                if key[0] == doi and (old_locations is None or locations != old_locations):
                    del self._checks[key]
            if checking:
                report["_article_locations"] = locations
