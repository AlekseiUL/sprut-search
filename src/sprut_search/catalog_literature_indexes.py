"""Article records from public indexes and bounded licensed passages from PMC."""
import os
import re
import threading
import time
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree as ET

from .catalog_literature_common import card, data, doi, located_passage, optional_doi, require, url, xml, year
from .source_http import SourceError
from .source_jats import parse_passages

ARXIV = "https://export.arxiv.org/api/query"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
OAI = "https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/"
OPENAIRE = "https://api.openaire.eu/graph/v4/research-products"
OPENALEX = "https://api.openalex.org/works"
DOAJ = "https://doaj.org/api/"
BXR = "https://api.biorxiv.org/details/"
_ARXIV_ID = r"(?:\d{4}\.\d{4,5}|[a-z][a-z.-]*/\d{7})(?:v[1-9]\d*)?"
_ARXIV_LOCK = threading.Lock()
_NCBI_LOCK = threading.Lock()


def _paced(get, lock, interval):
    def request(endpoint, **kwargs):
        with lock:
            try:
                return get(endpoint, **kwargs)
            finally:
                # Also space successive standalone CLI invocations on this host.
                time.sleep(interval)
    return request


def arxiv(op, value, limit, get):
    query = {"max_results": limit}
    if op == "resolve":
        target = require(_ARXIV_ID, value.removeprefix("arXiv:"), "arXiv identifier")
        query["id_list"] = target
    else:
        words = list(dict.fromkeys(re.findall(r"[\w]+(?:-[\w]+)*", value)))
        if not words:
            raise ValueError("Expected searchable words")
        # Separate topic words need not occur as one verbatim phrase in the record.
        query["search_query"] = " AND ".join('all:"' + word + '"' for word in words)
    raw = _paced(get, _ARXIV_LOCK, 3.05)(url(ARXIV, **query), headers={"Accept": "application/atom+xml"})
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
        out.append(card(ident, entry.findtext(atom + "title"), "https://arxiv.org/abs/" + ident,
                        "preprint", version=v[0] if v else None, year=year(entry.findtext(atom + "published")),
                        doi=optional_doi(entry.findtext("{http://arxiv.org/schemas/atom}doi"))))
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
        d = next((optional_doi(a["value"]) for a in row.get("articleids", []) if a["idtype"] == "doi"), None)
        identifiers = {source if source == "pmc" else "pmid": identifier}
        for item in row.get("articleids") or []:
            key, val = item.get("idtype"), str(item.get("value") or "")
            if key == "pubmed" and re.fullmatch(r"[1-9]\d*", val):
                identifiers["pmid"] = val
            if key == "pmc" and re.fullmatch(r"PMC[1-9]\d*", val):
                identifiers["pmc"] = val
        out.append(card(identifier, row["title"], landing, doi=d, year=year(row.get("pubdate")),
                        pmid=identifiers.get("pmid"), pmcid=identifiers.get("pmc")))
    return out


def pmc_passage(value, get):
    ident, sep, locator = value.partition("#")
    ident = require(r"PMC[1-9]\d{0,12}", ident.upper(), "PMC identifier")
    if not sep or not re.fullmatch(r"[\w:#./\[\]-]{1,210}", locator):
        raise ValueError("Expected PMCID#exact-JATS-locator")
    oai_id = "oai:pubmedcentral.nih.gov:" + ident[3:]
    raw = get(url(OAI, verb="GetRecord", metadataPrefix="pmc", identifier=oai_id),
              headers={"Accept": "application/xml"})
    if raw is None:
        return []
    tree = xml(raw, "pmc")
    ns = "{http://www.openarchives.org/OAI/2.0/}"
    error = tree.find(ns + "error")
    if error is not None:
        if error.get("code") == "idDoesNotExist":
            return []
        raise SourceError("pmc", "fulltext_unavailable")
    record = tree.find(ns + "GetRecord/" + ns + "record")
    if record is None or record.findtext(ns + "header/" + ns + "identifier") != oai_id:
        raise SourceError("pmc", "identity_mismatch")
    meta = record.find(ns + "metadata")
    if meta is None or len(meta) != 1:
        raise SourceError("pmc", "fulltext_unavailable")
    try:
        candidates = parse_passages(ET.tostring(meta[0], encoding="utf-8"), ident)
    except SourceError as e:
        raise SourceError("pmc", e.code) from None
    return located_passage("pmc", ident, locator, candidates, f"https://pmc.ncbi.nlm.nih.gov/articles/{ident}/")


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
        out.append(card(d + ("v" + v if v else ""), x["title"], landing, "preprint",
                        doi=d, year=year(x.get("date")), version=v))
    return out[:limit]


def openaire(op, value, limit, get):
    params = {"pageSize": limit, "select": "id,mainTitle,type,publicationDate,pids,version"}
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
        d = target or (next(iter(dois)) if len(dois) == 1 else None)
        ident = row["id"]
        address = "https://explore.openaire.eu/search/result?id=" + quote(ident, safe="")
        out.append(card(ident, row["mainTitle"], address, row["type"], doi=d, year=year(row.get("publicationDate")),
                        version=row.get("version"), attribution="OpenAIRE Graph (CC BY 4.0)",
                        license_url="https://creativecommons.org/licenses/by/4.0/"))
    return out


def openalex(op, value, limit, get):
    fields = {"select":"id,title,doi,publication_year,type"}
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
        payload = data(get, url(OPENALEX, search=value, per_page=limit, **fields))
        rows = payload["results"] if payload is not None else []
    out = []
    for row in rows[:limit]:
        ident = (row["id"] or "").removeprefix("https://openalex.org/")
        d = optional_doi(row.get("doi"))
        if not re.fullmatch(r"W[1-9]\d*", ident) or (identifier and identifier != ident) or (requested_doi and d != requested_doi):
            continue
        out.append(card(ident, row["title"], "https://openalex.org/" + ident, row.get("type") or "publication",
                        doi=d, year=row.get("publication_year")))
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
