"""Project a completed scientific report into evidence and open questions for a one-shot caller."""

import json

from .records import parse_id
from .source_fields import _doi_url

OPERATIONS = ("research", "verify_claim", "read_table")


def _fields(row, *names):
    return {name: row[name] for name in names if row.get(name) is not None}


def _passage(row):
    # The surrounding licensed text and table notes may qualify or reverse the apparent result.
    return _fields(row, "record_id", "doi", "evidence_id", "section", "locator", "url", "read_scope",
                   "text", "table", "context", "attribution", "license", "license_url")


def _citable(row):
    return all(row.get(key) for key in ("record_id", "text", "url", "locator", "attribution", "license_url"))


def _review_lead(row):
    passage = {**_passage(row), **_fields(row, "reading_hint")}
    size = len(row["text"]) + sum(len(p["text"]) for p in row.get("context", []))
    if size > 1800:
        # Truncating an unverified passage can remove a negation or population qualifier.
        for name in ("text", "context", "table"):
            passage.pop(name, None)
        passage["handoff"] = "Read the complete passage at this locator before drawing a conclusion."
    elif row.get("quantity_comparison"):
        passage["quantity_comparison"] = row["quantity_comparison"]
    return passage


def _attach_evidence(run, context, brief):
    evidence = {row["evidence_id"]: row for row in run.get("evidence", [])}
    claims = {row["claim_id"]: row for row in run.get("claims", [])}
    used = set()
    for finding in context.get("findings", []):
        rid = finding["record_id"]
        rows = [evidence[eid] for eid in finding["evidence_ids"] if eid in evidence
                and evidence[eid]["record_id"] == rid and _citable(evidence[eid])]
        if len(rows) != len(finding["evidence_ids"]) or not rows:
            brief["gaps"].append("A complete attributable citation was unavailable for " + rid + ".")
            continue
        item = {"record_id": rid, "evidence": [_passage(row) for row in rows]}
        # The verifier's quantitative context describes the single passage it matched.
        # Keep it on that citation. Table cells already include the authors' headers and notes.
        quantities = run.get("quantitative_context")
        if (quantities and run["operation"] == "verify_claim" and run.get("profile") != "offline"
                and run.get("verdict") in {"supports", "contradicts"} and len(evidence) == len(rows) == 1
                and not rows[0].get("table")):
            item["evidence"][0]["quantitative_context"] = quantities
        for passage in item["evidence"]:
            scope = context.get("evidence_scopes", {}).get(passage["evidence_id"])
            if scope:
                passage["read_scope"] = scope
        claim = claims.get(finding.get("claim_id"))
        if claim and claim["record_id"] == rid and claim["text"] != rows[0]["text"]:
            item["claim"] = claim["text"]
        brief["findings"].append(item)
        used.update(row["evidence_id"] for row in rows)

    # Evidence held for comparison (an insufficient verdict) is a reading lead, never a finding.
    leads = [*run.get("review_passages", []),
             *(row for eid, row in evidence.items() if eid not in used)]
    if leads:
        brief["manual_review"] = [_review_lead(row) for row in leads if _citable(row)]
    if run.get("nearby_locations"):
        brief["nearby_locations"] = run["nearby_locations"]
    if run.get("available_tables") and not run.get("cell"):
        if run["operation"] == "read_table":
            brief["available_tables"] = run["available_tables"]
        else:
            brief["available_tables"] = [_fields(t, "doi", "label", "locator", "url", "attribution", "license_url")
                                         for t in run["available_tables"]]


def _attach_sources(run, context, brief):
    handoffs = {row["record_id"]: row for row in context.get("primary_sources", [])}
    compared = {row["record_id"]: row for row in context.get("compared_sources", [])}
    records = {row["record_id"]: row for row in run.get("records", [])}
    located = {item["record_id"] for item in brief["findings"]}
    review_ids = {row["record_id"] for row in brief.get("manual_review", [])}
    for rid in dict.fromkeys([*compared, *records, *handoffs]):
        record = records.get(rid, {})
        source = _fields(record, "doi", "title", "kind", "year", "version", "url", "integrity", "identity_conflict")
        for link in record.get("relations", []):
            identifier = parse_id(link.get("id"))
            if link.get("direction") == "updated-by" and identifier and identifier[0] == "doi":
                source.setdefault("editorial_notices", []).append(_doi_url(identifier[1]))
        source.update(_fields(handoffs.get(rid, {}), "publisher_url", "archive_url", "reason"))
        source.update(_fields(compared.get(rid, {}), "doi", "publisher_url", "status", "reason", "lookup"))
        source["record_id"] = rid
        if source.get("status") in {None, "cited_finding"}:
            source["status"] = "metadata_only"
            if rid in located:
                source["status"] = "cited_finding"
            elif rid in review_ids:
                source["status"] = "passages_for_review"
            elif run["operation"] == "read_table" and run.get("available_tables") and record.get("doi") == run.get("doi"):
                source["status"] = "table_index"
        if run.get("answer_scope") == "catalog_record":
            # These fields were already rights-filtered by the catalog operation. Keep all
            # observation fields: a unit, interval or denominator can be provider-specific.
            source["status"] = record.get("read_scope", "metadata")
            fields = {k: v for k, v in record.items() if k not in {"provenance", "origins"}}
            if source["status"] == "metadata" and len(json.dumps(fields, ensure_ascii=False)) > 4000:
                source["handoff"] = "Consult the linked catalog record for its complete fields."
            else:
                source.update(fields)
        brief["sources"].append(source)
        if rid in compared and source["status"] not in {"cited_finding", "planned"}:
            brief["gaps"].append(f"{rid}: {source.get('reason') or source['status']}.")
    # An unresolved DOI still gives the reader a route to check the requested work.
    target = parse_id(run.get("doi"))
    if target and target[0] == "doi" and not any(s.get("doi") == target[1] for s in brief["sources"]):
        brief["sources"].append({"doi": target[1], "publisher_url": _doi_url(target[1]),
                                 "status": "unresolved_identifier"})


def brief_report(run):
    context = run.get("answer_context", {})
    brief = _fields(run, "operation", "status", "profile", "answer_scope", "clarification", "http_requests")
    brief.update(_fields(context, "first_check"))
    brief.update(findings=[], gaps=list(run.get("gaps", [])), sources=[])
    if run["status"] in {"needs_clarification", "invalid_input"}:
        if run["status"] == "needs_clarification":
            brief["sources"] = [dict(_fields(record, "title", "year", "doi", "url"), status="candidate")
                                for record in run.get("records", [])]
        return brief
    brief.update(_fields(context, "result", "missing_evidence_years", "next_check"))
    brief.update(_fields(run, "reason", "explanation", "verdict", "study_pair", "framework_name_fallback"))
    if run.get("plan", {}).get("dry_run") and run.get("profile") != "offline":
        brief["plan"] = _fields(run["plan"], "dry_run", "search_query", "providers", "identifier")
    if run.get("profile") != "offline" and run.get("question") and run.get("verdict") in {"supports", "contradicts"}:
        brief["tested_claim"] = run["question"]

    _attach_evidence(run, context, brief)
    _attach_sources(run, context, brief)
    for row in run.get("coverage", []):
        if row["status"] in {"not_called", "source_error"}:
            affected = " ".join(filter(None, (row.get("provider"), row.get("operation"), row.get("record_id"))))
            gap = f"{affected}: {row.get('reason') or row['status']}."
            if gap not in brief["gaps"]:
                brief["gaps"].append(gap)
    if run["status"] == "partial" and not brief["gaps"]:
        brief["gaps"] = [run.get("reason") or context.get("next_check") or "The requested result is only partial."]
    return brief
