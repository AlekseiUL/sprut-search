"""Bibliographic projection, identifier matching and duplicate reconciliation."""
import hashlib
import re
from collections import defaultdict
from urllib.parse import unquote

DOI = re.compile(r"10\.\d{4,9}/[^\s<>\"?#\x00-\x1f]+", re.I)
PMCID = re.compile(r"PMC[1-9]\d{0,12}", re.I)
PMID = re.compile(r"[1-9]\d{0,11}")
BIB_FIELDS = ("title", "kind", "doi", "pmid", "pmcid", "year", "authors",
              "url", "version", "integrity", "relations", "provider", "source_url",
              "open_access", "eric", "native_id", "licensed_abstract_available")


def parse_id(raw):
    if not isinstance(raw, str) or len(raw) > 512:
        return None
    value = raw.strip()
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)", "", value, flags=re.I)
    doi = unquote(doi).strip().lower()
    if DOI.fullmatch(doi):
        return "doi", doi
    eric = re.sub(r"^ERIC\s*:\s*", "", value, flags=re.I)
    if re.fullmatch(r"(?:ED|EJ)\d{6,8}", eric, re.I):
        return "eric", eric.upper()
    pmcid = re.sub(r"^PMCID\s*:\s*", "", value, flags=re.I)
    if PMCID.fullmatch(pmcid):
        return "pmcid", pmcid.upper()
    pmid = re.sub(r"^PMID\s*:\s*", "", value, flags=re.I)
    if PMID.fullmatch(pmid):
        return "pmid", pmid
    return None


def bib(row):
    """Only adapter-normalized fields cross the reporting and storage boundary."""
    record = {k: row[k] for k in BIB_FIELDS if k in row}
    for key in ("doi", "pmid", "pmcid", "eric"):
        value = parse_id(str(record.get(key) or ""))
        record[key] = value[1] if value and value[0] == key else None
    return record


def identities(row):
    keys = {(k, row[k]) for k in ("doi", "pmid", "pmcid", "eric") if row.get(k)}
    if not keys and row.get("native_id") and row.get("provider"):
        keys.add((row["provider"], row["native_id"]))
    return keys


def compatible(left, right):
    return all(not left.get(k) or not right.get(k) or left[k] == right[k]
               for k in ("doi", "pmid", "pmcid", "eric"))


def reconcile(rows):
    """Connect records through exact identifiers. Keep ambiguous crosswalks apart."""
    severity = {"unknown": 0, "corrected": 1, "correction_notice": 2, "expression_of_concern": 3,
                "retraction_notice": 4, "withdrawn": 5, "retracted": 6}
    groups = {}
    owners = defaultdict(set)
    for index, (raw, rank) in enumerate(rows):
        row = bib(raw)
        keys = identities(row)
        if not keys or not row.get("title"):
            continue
        candidates = sorted(set().union(*(owners[key] for key in keys)))
        matches = [i for i in candidates if compatible(row, groups[i])]
        if any(not compatible(groups[a], groups[b]) for a in matches for b in matches):
            # A shared secondary ID with conflicting DOIs cannot establish identity.
            matches = []
        combined = {"origins": [], "source_ranks": {}, "relations": [], "integrity": "unknown"}
        origin = {"provider": row.get("provider"), "url": row.get("source_url")}
        incoming = dict(row, origins=[origin], source_ranks={row["provider"]: rank})
        parts = [*(groups[i] for i in matches), incoming]
        for part in parts:
            for key, value in part.items():
                if key == "field_sources":
                    continue
                if key == "integrity":
                    if value and severity.get(value, 1) > severity.get(combined[key], 0):
                        combined[key] = value
                elif key in ("relations", "origins"):
                    for item in value or []:
                        if item not in combined[key]:
                            combined[key].append(item)
                elif key == "source_ranks":
                    for provider, position in value.items():
                        combined[key][provider] = min(position, combined[key].get(provider, position))
                elif key == "authors":
                    if not combined.get("authors"):
                        combined["authors"] = value or []
                elif value is not None and (combined.get(key) is None or
                      (key == "kind" and combined[key] in ("publication", "other"))):
                    combined[key] = value
        # Preserve where the selected value came from, including earlier reconciliations.
        field_sources = {}
        for key in ("title", "year", "authors", "kind", "doi", "pmid", "pmcid", "eric", "version", "native_id"):
            if not combined.get(key):
                continue
            for part in parts:
                if part.get(key) == combined[key]:
                    for source in part.get("field_sources", {}).get(key, part["origins"]):
                        if source not in field_sources.setdefault(key, []):
                            field_sources[key].append(source)
        combined["field_sources"] = field_sources
        for i in matches:
            for key in identities(groups.pop(i)):
                owners[key].remove(i)
        groups[index] = combined
        for key in identities(combined):
            owners[key].add(index)
    for group in groups.values():
        key, val = next(((k, group[k]) for k in ("doi", "pmcid", "pmid", "eric") if group.get(k)),
                        (group.get("provider"), group.get("native_id")))
        group.update(record_id=f"{key}:{val}", read_scope="metadata",
                     reuse="bibliographic_facts", access="open" if group.get("open_access") else "unknown")
        if any(len(owners[key]) > 1 for key in identities(group)):
            group["identity_conflict"] = True
            sig = repr(sorted(identities(group))).encode()
            group["record_id"] += "@" + hashlib.sha256(sig).hexdigest()[:10]
    return list(groups.values())
