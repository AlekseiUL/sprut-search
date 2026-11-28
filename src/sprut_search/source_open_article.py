"""Author abstracts deposited by publishers in Crossref's works API."""

import re
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

from .source_fields import _doi_url
from .source_http import SourceError
from .source_jats import _clean, _grant, _inline_text, _segments, needs_context_review


_JATS = "http://www.ncbi.nlm.nih.gov/JATS1"
_RUN_DEPOSITS = ContextVar("sprut_crossref_deposits", default=None)
_RESTRICTED = re.compile(
    r"©|\bcopyright\b|\ball rights reserved\b|\b(?:reprinted|reproduced|quoted) (?:with|by|from)\b", re.I
)
_INLINE_HEADING = re.compile(r"^(background|introduction|objectives?|aims?|methods?|results?|"
                             r"findings|conclusions?|limitations)\s*[:.]\s+", re.I)


@contextmanager
def use_run_deposits():
    """Reuse permitted source material only within this public research or claim check."""
    token = _RUN_DEPOSITS.set({})
    try:
        yield
    finally:
        _RUN_DEPOSITS.reset(token)


def remember_deposit(item, record, eligible):
    deposits = _RUN_DEPOSITS.get()
    doi = record["doi"]
    if deposits is None:
        return
    if doi in deposits:
        # Multiple deposits could disagree about a version or grant. Recheck the exact DOI.
        deposits[doi] = None
    elif len(deposits) < 32:
        deposits[doi] = abstract_passages(item, record) if eligible else None


def run_deposit(doi):
    return (_RUN_DEPOSITS.get() or {}).get(doi)


def _active_vor_license(item):
    """Require an explicit grant for the version of record, already in effect."""
    entries = item.get("license")
    if not isinstance(entries, list):
        raise SourceError("crossref", "rights_unknown")
    now = datetime.now(timezone.utc)
    grants = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise SourceError("crossref", "rights_unknown")
        version = entry.get("content-version")
        if version in ("am", "tdm"):
            continue
        if version != "vor":
            raise SourceError("crossref", "rights_unknown")
        start = entry.get("start")
        if not isinstance(start, dict) or not isinstance(start.get("date-time"), str):
            raise SourceError("crossref", "rights_unknown")
        try:
            effective = datetime.fromisoformat(start["date-time"].replace("Z", "+00:00"))
            if (effective.utcoffset() is None or effective > now or not isinstance(entry.get("URL"), str)
                    or ("date-parts" in start and start["date-parts"] != [
                        [effective.year, effective.month, effective.day]])):
                raise ValueError
            grant = _grant(entry["URL"])
        except (ValueError, OverflowError, SourceError):
            raise SourceError("crossref", "rights_unknown") from None
        grants.add(grant)
    if len(grants) != 1:
        raise SourceError("crossref", "rights_unknown")
    return next(iter(grants))


def _paragraphs(abstract):
    # Crossref returns JATS fragments with or without an outer abstract element.
    # Only standalone prose and structured JATS sections have stable locators here.
    if not isinstance(abstract, str) or not abstract.strip() or len(abstract) > 40_000:
        return []
    if "<!" in abstract or "<?" in abstract or _RESTRICTED.search(abstract):
        return []
    try:
        root = ET.fromstring(f'<deposit xmlns:jats="{_JATS}">{abstract}</deposit>')
    except (ValueError, ET.ParseError):
        return []
    for node in root.iter():
        node.tag = node.tag.removeprefix("{" + _JATS + "}")
        if node.tag in ("attrib", "permissions", "copyright-statement", "license", "disp-quote") or any(
            key in node.attrib for key in ("specific-use", "abstract-type", "applies_to")
        ):
            return []
    if _RESTRICTED.search("".join(root.itertext())):
        return []
    if len(root) == 1 and root[0].tag == "abstract" and not (
        (root.text or "").strip() or (root[0].tail or "").strip()
    ):
        root = root[0]
    if not len(root):
        rendered = _clean(root.text or "")
        label = _INLINE_HEADING.match(rendered)
        return [("abstract/p[1]", rendered, f"Abstract / {label[1]}" if label else "Abstract")]
    paragraphs = []

    def walk(container, path, depth, parent_heading):
        if depth > 8 or (container.text or "").strip():
            return False
        counts = {"p": 0, "title": 0, "sec": 0}
        heading = parent_heading
        for node in container:
            if node.tag not in counts or (node.tail or "").strip():
                return False
            counts[node.tag] += 1
            child_path = f"{path}/{node.tag}[{counts[node.tag]}]"
            if node.tag == "title":
                title = _inline_text(node)
                if title is None:
                    return False
                title = _clean(title)
                heading = parent_heading if title.casefold() == "abstract" else f"{parent_heading} / {title}"
            elif node.tag == "p":
                rendered = _inline_text(node)
                if rendered:
                    rendered = _clean(rendered)
                    label = _INLINE_HEADING.match(rendered)
                    section = f"{heading} / {label[1]}" if label else heading
                    paragraphs.append((child_path, rendered, section))
            elif node.tag == "sec" and not walk(node, child_path, depth + 1, heading):
                return False
        return True

    return paragraphs if walk(root, "abstract", 0, "Abstract") else []


def abstract_eligible(item, record):
    if (item.get("type") != "journal-article" or item.get("updated-by") or item.get("update-to")
            or not item.get("abstract") or not record.get("authors")
            or not record.get("title") or record["kind"] != "publication" or record["integrity"] != "unknown"):
        return False
    try:
        _active_vor_license(item)
    except SourceError:
        return False
    return any(12 <= len(text) for _, text, _ in _paragraphs(item["abstract"]))


def abstract_passages(item, record):
    if not record.get("title") or not record.get("authors"):
        raise SourceError("crossref", "attribution_unavailable")
    if (record["integrity"] != "unknown" or record["kind"] in ("correction", "retraction")
            or item.get("updated-by") or item.get("update-to")):
        raise SourceError("crossref", "editorial_notice")
    if item.get("type") != "journal-article" or record["kind"] != "publication":
        return []
    label, license_url = _active_vor_license(item)
    authors = ", ".join(record["authors"][:3]) + (" et al." if len(record["authors"]) > 3 else "")
    passages = []
    for locator, paragraph, section in _paragraphs(item.get("abstract")):
        parts = list(_segments(paragraph))
        for i, (text, suffix) in enumerate(parts):
            context = []
            if suffix and len(paragraph) <= 2400:
                context = [{"text": paragraph, "locator": locator}]
            elif suffix:
                for j in (i - 1, i + 1):
                    if 0 <= j < len(parts):
                        peer_text, peer_suffix = parts[j]
                        context.append({"text": peer_text, "locator": locator + peer_suffix})
            passages.append({
                "text": text, "locator": locator + suffix, "section": section, "context": context,
                "read_scope": "abstract_passage", "doi": record["doi"], "url": _doi_url(record["doi"]),
                "source_url": record["source_url"], "license": label, "license_url": license_url,
                "attribution": authors + " · " + record["title"],
            })
            if needs_context_review(paragraph, text):
                passages[-1]["requires_context_review"] = True
    return passages
