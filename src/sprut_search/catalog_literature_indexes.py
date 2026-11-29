"""Article records from public indexes and bounded licensed passages from PMC."""
import os
import re
import threading
import time
from decimal import Decimal, InvalidOperation
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree as ET

from .catalog_literature_common import card, data, doi, located_passage, optional_doi, passage_in_scope, require, safe_link, url, xml, year
from .source_http import SourceError, reserve_pacing_interval
from .discovery import framework_passage_priority, framework_pattern, matches_framework_topic
from .source_fields import _types
from .source_jats import parse_passages

ARXIV = "https://export.arxiv.org/api/query"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
OAI = "https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/"
OPENAIRE = "https://api.openaire.eu/graph/v4/research-products"
OPENALEX = "https://api.openalex.org/works"
OPENALEX_BUDGET = "https://api.openalex.org/rate-limit"
DOAJ = "https://doaj.org/api/"
BXR = "https://api.biorxiv.org/details/"
_ARXIV_ID = r"(?:\d{4}\.\d{4,5}|[a-z][a-z.-]*/\d{7})(?:v[1-9]\d*)?"
_ARXIV_WITHDRAWAL = re.compile(r"^(?:\[withdrawn\]|withdrawn(?:$|\s+by\b|[:,.])|"
                               r"this (?:work|paper|preprint|submission|article) "
                               r"(?:has been|was|is) withdrawn\b)", re.I)
_ARXIV_METHOD_WARNING = re.compile(r"\b(?:critical|serious|fundamental) (?:errors?|flaws?) in "
                                   r"(?:the|our) (?:methodology|experimental (?:setup|design)|analysis)\b", re.I)
_NCBI_LOCK = threading.Lock()


def _paced(get, lock, interval):
    def request(endpoint, **kwargs):
        with reserve_pacing_interval(interval) as deadline:
            wait = -1 if deadline is None else max(0, deadline - time.monotonic())
            if wait == 0 or not lock.acquire(timeout=wait):
                raise SourceError(urlsplit(endpoint).hostname, "time_budget_exhausted")
            try:
                try:
                    return get(endpoint, **kwargs)
                finally:
                    # Also space successive standalone CLI invocations on this host.
                    time.sleep(interval)
            finally:
                lock.release()
    return request


def arxiv(op, value, limit, get):
    query = {"max_results": limit}
    phrase = None
    if op == "resolve":
        target = require(_ARXIV_ID, value.removeprefix("arXiv:"), "arXiv identifier")
        query["id_list"] = target
    elif named := re.fullmatch(r'"([\w]+(?:[ -][\w]+){0,8})"(?: ([\w -]+))?', value):
        name, context = named.groups()
        phrase = framework_pattern(name)
        terms = (context or "").split()
        query["search_query"] = " AND ".join([f'abs:"{name}"', *(f'all:"{word}"' for word in terms)])
    else:
        words = list(dict.fromkeys(re.findall(r"[\w]+(?:-[\w]+)*", value)))
        if not words:
            raise ValueError("Expected searchable words")
        # Separate topic words need not occur as one verbatim phrase in the record.
        query["search_query"] = " AND ".join('all:"' + word + '"' for word in words)
    raw = get(url(ARXIV, **query), headers={"Accept": "application/atom+xml"})
    if raw is None:
        return []
    feed = xml(raw, "arxiv")
    atom = "{http://www.w3.org/2005/Atom}"
    if feed.tag != atom + "feed":
        raise SourceError("arxiv", "invalid_response")
    out = []
    for entry in feed.findall(atom + "entry"):
        href = entry.findtext(atom + "id", "")
        ident = urlsplit(href).path.removeprefix("/abs/")
        if entry.findtext(atom + "title") == "Error":
            raise SourceError("arxiv", "invalid_response")
        if not re.fullmatch(_ARXIV_ID, ident):
            continue
        if op == "resolve" and target not in (ident, re.sub(r"v\d+$", "", ident)):
            continue
        v = re.search(r"v\d+$", ident)
        arxiv_ns = "{http://arxiv.org/schemas/atom}"
        title = entry.findtext(atom + "title", "")
        comment = entry.findtext(arxiv_ns + "comment", "").strip()
        integrity = None
        if _ARXIV_WITHDRAWAL.search(title.strip()) or _ARXIV_WITHDRAWAL.search(comment):
            integrity = "withdrawn"
        elif _ARXIV_METHOD_WARNING.search(comment):
            integrity = "expression_of_concern"
        related = optional_doi(entry.findtext(arxiv_ns + "doi"))
        relations = []
        if related:
            # arXiv's author-supplied DOI often belongs to a journal publication.
            # The versioned arXiv identifier is the identity of this preprint.
            bare = re.sub(r"v\d+$", "", ident).lower()
            if related == "10.48550/arxiv." + bare:
                kind = "concept_doi"
            else:
                kind = "journal_version_doi" if entry.findtext(arxiv_ns + "journal_ref") else "associated_doi"
            relations.append(dict(type=kind, id=related))
        abstract_fields = {}
        if phrase:
            summary = " ".join(entry.findtext(atom + "summary", "").split())
            if not phrase.search(summary) or not matches_framework_topic(terms, title + " " + summary):
                continue
            # Only descriptive API metadata (including the abstract) is CC0.
            # Hand off a complete sentence for inspection; a name alone does not prove use.
            sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", summary)
            authors = [node.text.strip() for node in entry.findall(atom + "author/" + atom + "name") if node.text]
            if authors and not integrity:
                matches = [(position, sentence) for position, sentence in enumerate(sentences, 1)
                           if phrase.search(sentence) and len(sentence) <= 650]
                if matches:
                    position, sentence = max(matches, key=lambda item: framework_passage_priority(item[1], phrase, terms))
                    abstract_fields = dict(text=sentence, locator=f"abstract/sentence[{position}]",
                                           attribution=", ".join(authors[:3]) + (" et al." if len(authors) > 3 else ""),
                                           license_url="https://creativecommons.org/publicdomain/zero/1.0/")
        out.append(card(ident, title, "https://arxiv.org/abs/" + ident,
                        "preprint", version=v[0] if v else None, year=year(entry.findtext(atom + "published")),
                        relations=relations or None, integrity=integrity, **abstract_fields))
    return out[:limit]


def ncbi(source, op, value, limit, get):
    if op == "passage":
        return pmc_passage(value, get)
    get = _paced(get, _NCBI_LOCK, 0.35)
    args = {"tool": "sprut-search", "db": source, "retmode": "json"}
    if contact := os.getenv("SPRUT_NCBI_EMAIL"):
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", contact):
            raise SourceError(source, "invalid_contact")
        args["email"] = contact
    if op == "resolve":
        pattern = r"(?:PMC)?([1-9]\d{0,11})" if source == "pmc" else r"(?:PMID:\s*)?([1-9]\d{0,11})"
        m = re.fullmatch(pattern, value, re.I)
        if not m:
            raise ValueError("Expected PMID or PMCID for the selected database")
        ids = [m[1]]
    else:
        result = data(get, url(EUTILS + "esearch.fcgi", term=value, retmax=limit, **args))
        if result is None:
            return []
        ids = [str(i) for i in result["esearchresult"]["idlist"][:limit] if re.fullmatch(r"[1-9]\d*", str(i))]
    if not ids:
        return []
    summary = data(get, url(EUTILS + "esummary.fcgi", id=",".join(ids), **args))
    if summary is None:
        return []
    rows = summary["result"]
    out = []
    for uid in ids:
        row = rows.get(uid) or {}
        if row.get("uid") != uid or not row.get("title") or row.get("error"):
            continue
        identifier = ("PMC" if source == "pmc" else "") + uid
        landing = ("https://pmc.ncbi.nlm.nih.gov/articles/" if source == "pmc" else
                   "https://pubmed.ncbi.nlm.nih.gov/") + identifier + "/"
        ids_by_type = {"pmid": set(), "pmcid": set(), "doi": set()}
        primary = "pmcid" if source == "pmc" else "pmid"
        ids_by_type[primary].add(identifier)
        for item in row.get("articleids") or []:
            key, val = item.get("idtype"), str(item.get("value") or "")
            if key == "pubmed" and re.fullmatch(r"[1-9]\d*", val):
                ids_by_type["pmid"].add(val)
            if key == "pmc" and re.fullmatch(r"PMC[1-9]\d*", val):
                ids_by_type["pmcid"].add(val)
            if key == "doi" and (d := optional_doi(val)):
                ids_by_type["doi"].add(d)
        conflict = any(len(values) > 1 for values in ids_by_type.values())
        crosswalk = {k: next(iter(values)) for k, values in ids_by_type.items() if len(values) == 1 and not conflict}
        crosswalk[primary] = identifier
        hit = card(identifier, row["title"], landing, year=year(row.get("pubdate")),
                   identity_conflict=True if conflict else None, integrity="unknown", **crosswalk)
        _types(hit, row.get("pubtype") or [])
        out.append(hit)
    return out


def pmc_passage(value, get):
    ident, sep, locator = value.partition("#")
    ident = require(r"PMC[1-9]\d{0,12}", ident.upper(), "PMC identifier")
    if not sep or not re.fullmatch(r"[\w:#./\[\]-]{1,210}", locator):
        raise ValueError("Expected PMCID#exact-JATS-locator")
    rows = pmc_article_passages(ident, get)
    return located_passage("pmc", ident, locator, rows, f"https://pmc.ncbi.nlm.nih.gov/articles/{ident}/")


def pmc_article_passages(ident, get, expected_doi=None):
    """Read the exact PMC OAI donor record and preserve versioned, licensed attribution."""
    ident = require(r"PMC[1-9]\d{0,12}", ident.upper(), "PMC identifier")
    if expected_doi is not None:
        expected_doi = doi(expected_doi)
    oai_id = "oai:pubmedcentral.nih.gov:" + ident[3:]
    raw = get(url(OAI, verb="GetRecord", metadataPrefix="pmc", identifier=oai_id),
              headers={"Accept": "application/xml"})
    if raw is None:
        return []
    try:
        tree = xml(raw, "pmc")
    except (ET.ParseError, ValueError, LookupError):
        raise SourceError("pmc", "invalid_xml") from None
    ns = "{http://www.openarchives.org/OAI/2.0/}"
    error = tree.find(ns + "error")
    if error is not None:
        if error.get("code") == "idDoesNotExist":
            return []
        raise SourceError("pmc", "fulltext_unavailable")
    records = tree.findall(ns + "GetRecord/" + ns + "record")
    if len(records) != 1 or records[0].findtext(ns + "header/" + ns + "identifier") != oai_id:
        raise SourceError("pmc", "identity_mismatch")
    record = records[0]
    if record.find(ns + "header").get("status") == "deleted":
        return []
    meta = record.find(ns + "metadata")
    if meta is None or len(meta) != 1:
        raise SourceError("pmc", "fulltext_unavailable")
    ids = meta[0].findall("{*}front/{*}article-meta/{*}article-id")
    article_ids = set()
    article_dois = set()
    versions = set()
    for element in ids:
        key, val = element.get("pub-id-type"), (element.text or "").strip()
        if key in ("pmc", "pmcid"):
            article_ids.add(val.upper().removeprefix("PMC"))
        elif key == "doi":
            article_dois.add(val.lower())
        elif key == "pmcid-ver":
            versions.add(val)
    if article_ids != {ident[3:]} or len(article_dois) > 1:
        raise SourceError("pmc", "identity_mismatch")
    try:
        candidates = parse_passages(ET.tostring(meta[0], encoding="utf-8"), ident, expected_doi)
    except SourceError as e:
        raise SourceError("pmc", e.code) from None
    out = []
    version = next(iter(versions)) if len(versions) == 1 else ""
    for item in candidates:
        if not passage_in_scope(item):
            continue
        anchor = urlsplit(item["url"]).fragment
        item["url"] = f"https://pmc.ncbi.nlm.nih.gov/articles/{ident}/" + ("#" + anchor if anchor else "")
        if re.fullmatch(ident + r"\.[1-9]\d*", version):
            item["version"] = version
        out.append(item)
    return out


def biorxiv(source, value, limit, get):
    d = doi(value)
    payload = data(get, BXR + source + "/" + quote(d, safe="/"))
    if payload is None:
        return []
    rows = payload["collection"]
    out = []
    for x in reversed(rows):
        if optional_doi(x.get("doi")) != d or (x.get("server") or "").lower() != source:
            continue
        v = str(x.get("version") or "")
        landing = f"https://www.{source}.org/content/{quote(d, safe='/')}" + (f"v{v}" if v.isdigit() else "")
        published = optional_doi(x.get("published"))
        # A bioRxiv/medRxiv DOI identifies a manuscript across deposited versions.
        out.append(card(d + ("v" + v if v else ""), x["title"], landing, "preprint",
                        doi=d, year=year(x.get("date")), version=v,
                        relations=[dict(type="is_preprint_of", id=published)] if published and published != d else None))
    return out[:limit]


def openaire(op, value, limit, get):
    params = {"pageSize": limit, "select": "id,mainTitle,type,publicationDate,pids,version,projects"}
    target = doi(value) if op == "resolve" else None
    if target:
        params["filter"] = "ids.doi:" + target
    else:
        params["search"] = value
    payload = data(get, url(OPENAIRE, **params))
    if payload is None:
        return []
    out = []
    for row in payload["results"][:limit]:
        dois = {optional_doi(p.get("value")) for p in row.get("pids") or [] if p.get("scheme") == "doi"} - {None}
        if target and target not in dois:
            continue
        d = next(iter(dois)) if len(dois) == 1 else None
        relations = [dict(type="member_doi", id=member) for member in sorted(dois)[:10]] if len(dois) > 1 else []
        relations.extend(dict(type="funded_by", id=p["id"]) for p in (row.get("projects") or [])[:10] if p.get("id"))
        ident = row["id"]
        address = "https://explore.openaire.eu/search/result?id=" + quote(ident, safe="")
        out.append(card(ident, row["mainTitle"], address, row["type"], doi=d, year=year(row.get("publicationDate")),
                        version=row.get("version"), matched_doi=target if len(dois) > 1 else None,
                        member_doi_count=len(dois) if len(dois) > 1 else None, relations=relations or None,
                        attribution="OpenAIRE Graph (CC BY 4.0)",
                        license_url="https://creativecommons.org/licenses/by/4.0/"))
    return out


def _free_search_key(get):
    key = os.getenv("SPRUT_OPENALEX_KEY")
    if not key:
        raise SourceError("openalex", "key_required")
    if os.getenv("SPRUT_OPENALEX_FREE_ACCOUNT") != "1":
        raise SourceError("openalex", "free_account_confirmation_required")
    headers = {"Authorization": "Bearer " + key}
    payload = data(get, OPENALEX_BUDGET, headers=headers)
    try:
        budget = payload["rate_limit"]
        daily, remaining, prepaid, search_cost = (Decimal(str(v)) for v in (
            budget["daily_budget_usd"], budget["daily_remaining_usd"], budget["prepaid_balance_usd"],
            budget["endpoint_costs_usd"]["search"]))
        # The provider's published free personal allowance is $1/day. A modified
        # plan, unknown budget or prepaid balance needs a new review.
        free = all(v.is_finite() for v in (daily, remaining, prepaid, search_cost)) and (
            daily == 1 and prepaid == 0 and 0 < search_cost <= remaining <= daily)
    except (TypeError, KeyError, InvalidOperation):
        free = False
    if not free:
        raise SourceError("openalex", "free_budget_unverified")
    return headers


def openalex(op, value, limit, get):
    # A reference list can be very large. Read it only for the one work the caller resolved.
    fields = {"select": "id,title,doi,publication_year,type"}
    if op == "resolve":
        fields["select"] += ",referenced_works,best_oa_location"
    identifier = requested_doi = None
    if op == "resolve":
        if re.fullmatch(r"W[1-9]\d{0,15}", value.upper()):
            identifier = value.upper()
            suffix = identifier
        else:
            requested_doi = doi(value)
            suffix = "https://doi.org/" + quote(requested_doi, safe="/")
        payload = data(get, url(OPENALEX + "/" + suffix, **fields))
        rows = [payload] if payload else []
    else:
        headers = _free_search_key(get) if op == "search_free_key" else None
        payload = data(get, url(OPENALEX, search=value, per_page=limit, **fields), headers=headers)
        rows = payload["results"] if payload is not None else []
    out = []
    for row in rows[:limit]:
        ident = (row["id"] or "").removeprefix("https://openalex.org/")
        d = optional_doi(row.get("doi"))
        if not re.fullmatch(r"W[1-9]\d*", ident) or (identifier and identifier != ident) or (requested_doi and d != requested_doi):
            continue
        refs = [dict(type="references", id=ref.rsplit("/", 1)[-1]) for ref in row.get("referenced_works") or []
                if isinstance(ref, str) and re.fullmatch(r"https://openalex\.org/W[1-9]\d*", ref)]
        oa = row.get("best_oa_location") or {}
        landing = safe_link(oa.get("landing_page_url"))
        out.append(card(ident, row["title"], "https://openalex.org/" + ident, row.get("type") or "publication",
                        doi=d, year=row.get("publication_year"), relations=refs[:10] or None,
                        indexed_reference_count=len(refs) if "referenced_works" in row else None,
                        oa_location=dict(url=landing, version=oa.get("version"), reported_license=oa.get("license"))
                        if oa.get("is_oa") and landing else None))
    return out


def doaj(op, value, limit, get):
    if op == "resolve":
        ident = require(r"[0-9a-f]{32}", value.lower(), "DOAJ article ID")
        payload = data(get, DOAJ + "articles/" + ident)
        rows = [payload] if payload and payload["id"] == ident else []
    else:
        payload = data(get, url(DOAJ + "search/articles/" + quote(value, safe=""), pageSize=limit))
        rows = payload["results"] if payload is not None else []
    out = []
    for row in rows[:limit]:
        ident = require(r"[0-9a-f]{32}", row["id"], "DOAJ article ID")
        meta = row["bibjson"]
        d = next((optional_doi(a.get("id")) for a in meta.get("identifier", []) if a.get("type") == "doi"), None)
        out.append(card(ident, meta["title"], "https://doaj.org/article/" + ident, doi=d, year=year(meta.get("year"))))
    return out
