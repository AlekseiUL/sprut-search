"""Public metadata lookups. Only projected bibliographic fields leave these adapters."""

import json
import re
from urllib.parse import quote, urlencode

from .records import parse_id
from .source_fields import _base, _doi, _doi_url, _name, _text, _types, _year
from .source_special import eric_rows
from .source_http import BASE, SourceError, fetch, fetch_json
from .source_jats import parse_passages
from .source_open_article import abstract_eligible, abstract_passages, remember_deposit

PROVIDERS = tuple(BASE)


def _crossref(item):
    doi = _doi(item.get("DOI"))
    titles = item.get("title") or []
    if not doi or not titles:
        return None
    record = _base("crossref", titles[0], doi, _doi_url(doi), BASE["crossref"] + "/" + quote(doi, safe="/"))
    record["authors"] = [name for p in (item.get("author") or []) if (name := _name(p))]
    for field in ("published", "published-print", "published-online", "issued"):
        parts = (item.get(field) or {}).get("date-parts") or []
        if parts and parts[0] and (year := _year(parts[0][0])):
            record["year"] = year
            break
    labels = [item.get("type")]
    # A notice points to the original via update-to; the original instead
    # points to one or more notices via updated-by. Keep the direction.
    notice_labels = {"retraction": "retraction of publication", "correction": "correction",
                     "erratum": "correction", "expression_of_concern": "expression of concern"}
    original_labels = {"retraction": "retracted publication", "partial_retraction": "retracted publication",
                       "withdrawal": "withdrawn", "removal": "withdrawn", "correction": "corrected",
                       "erratum": "corrected", "expression_of_concern": "expression of concern"}
    for direction, mapping in (("updated-by", original_labels), ("update-to", notice_labels)):
        for link in (item.get(direction) or []):
            relation = _text(link.get("type"), 80)
            if label := mapping.get(relation):
                labels.append(label)
            if linked := _doi(link.get("DOI")):
                record["relations"].append({"type": relation, "direction": direction, "id": linked,
                                            "source": _text(link.get("source"), 80) or "Crossref"})
    for key, links in (item.get("relation") or {}).items():
        for link in links:
            if linked := _text(link.get("id"), 400):
                record["relations"].append({"type": _text(key, 80), "id": linked})
    _types(record, labels)
    eligible = abstract_eligible(item, record)
    if eligible:
        record["licensed_abstract_available"] = True
    remember_deposit(item, record, eligible)
    return record


def _datacite(item):
    data = item["attributes"]
    doi = _doi(data.get("doi"))
    titles = data.get("titles") or []
    if not doi or not titles:
        return None
    record = _base("datacite", titles[0].get("title"), doi, _doi_url(doi), BASE["datacite"] + "/" + quote(doi, safe="/"))
    record["authors"] = [name for p in (data.get("creators") or []) if (name := _name(p))]
    record["year"] = _year(data.get("publicationYear"))
    record["version"] = _text(data.get("version"), 80) or None
    for link in (data.get("relatedIdentifiers") or []):
        if linked := _text(link.get("relatedIdentifier"), 400):
            record["relations"].append({"type": _text(link.get("relationType"), 80), "id": linked})
    types = data.get("types") or {}
    if types.get("resourceTypeGeneral") not in {"JournalArticle", "Text", "Book", "ConferencePaper", "Dissertation", "Preprint"}:
        record["kind"] = "other"
    _types(record, [types.get("resourceTypeGeneral"), types.get("resourceType")])
    return record


def _epmc(item):
    source = item.get("source")
    identifier = _text(item.get("id"), 120)
    if not re.fullmatch(r"[A-Z]{2,12}", source or "") or not identifier:
        return None
    doi = _doi(item.get("doi"))
    url = "https://europepmc.org/article/" + source + "/" + quote(identifier, safe="")
    record = _base("europe_pmc", item.get("title"), doi, _doi_url(doi) if doi else url, url)
    for field, candidate in (("pmcid", item.get("pmcid")),
                             ("pmid", item.get("pmid") or (identifier if source == "MED" else ""))):
        parsed = parse_id(candidate)
        if parsed and parsed[0] == field:
            record[field] = parsed[1]
    record["authors"] = [s for p in (item.get("authorString") or "").split(", ") if (s := _text(p, 160))]
    record["year"] = _year(item.get("pubYear"))
    record["open_access"] = {"Y": True, "N": False}.get(item.get("isOpenAccess"))
    pub_types = (item.get("pubTypeList") or {}).get("pubType") or []
    raw_type = _text(item.get("pubType"))
    _types(record, list(pub_types) + re.split(r"[;,]", raw_type) + (["preprint"] if source == "PPR" else []))
    return record


def _rows(provider, data, singleton=False):
    if data is None:
        if singleton:
            return []
        raise SourceError(provider, "unavailable")
    try:
        if provider == "crossref":
            values = [data["message"]] if singleton else data["message"]["items"]
            parse = _crossref
        elif provider == "datacite":
            values = [data["data"]] if singleton else data["data"]
            parse = _datacite
        else:
            values = data["resultList"]["result"]
            parse = _epmc
        if not isinstance(values, list):
            raise ValueError
        result = []
        for value in values:
            row = parse(value)
            if row and row["title"]:
                result.append(row)
            elif singleton:
                raise ValueError
        return result
    except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        raise SourceError(provider, "invalid_response") from None


def _request_rows(provider, suffix="", params=None, singleton=False):
    url = BASE[provider] + suffix
    if params:
        url += "?" + urlencode(params)
    return _rows(provider, fetch_json(provider, url), singleton)


def search(provider, query, limit=5, kind=None, *, foundational=False):
    """Search at most 20 candidates in one public index, preserving its rank."""
    if provider in ("zenodo", "github", "arxiv", "pubmed"):
        from . import catalog_literature, catalog_lookup
        report = catalog_lookup.lookup(
            provider, "search", query, families=(catalog_literature,), limit=min(10, limit)
        )
        if report["status"] not in ("ok", "empty"):
            raise SourceError(provider, report["coverage"][0]["reason"] or "unavailable")
        result = []
        for card in report["records"]:
            item = _base(provider, card["title"], card.get("doi"), card["url"], card["url"])
            item.update(native_id=str(card["id"]), version=card.get("version"), year=card.get("year"),
                        pmid=card.get("pmid"), pmcid=card.get("pmcid"), relations=card.get("relations") or [])
            _types(item, [card["kind"]])
            if card.get("integrity", "unknown") != "unknown" and item["integrity"] == "unknown":
                item["integrity"] = card["integrity"]
            if provider == "github":
                item["kind"] = "software"
            if provider == "arxiv":
                item["kind"] = "preprint"
                if card.get("text") and card.get("locator"):
                    item["abstract_match"] = {k: card[k] for k in ("text", "url", "locator", "attribution", "license_url")}
            result.append(item)
        return result
    return search_core(provider, query, limit, kind, foundational=foundational)


def search_core(provider, query, limit=5, kind=None, *, foundational=False):
    """Search one of the four original indexes directly, including from the catalog."""
    if provider not in BASE:
        raise ValueError("unknown provider")
    if not isinstance(query, str) or not query.strip() or len(query) > 1500:
        raise ValueError("invalid search query")
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("limit must be 1–20")
    if provider == "eric":
        return eric_rows(query, limit)
    if provider == "crossref":
        params = {"query.bibliographic": query, "rows": limit}
    elif provider == "datacite":
        params = {"query": query, "page[size]": limit}
        if kind in ("dataset", "software"):
            params["resource-type-id"] = kind
    else:
        params = {"query": query, "format": "json", "resultType": "lite", "pageSize": limit}
        if foundational:
            words = " ".join(re.findall(r"[\w-]+", query))
            params.update(query=f'TITLE:"{words}"', sort="CITED DESC")
    return _request_rows(provider, "/search" if provider == "europe_pmc" else "", params)[:limit]


def search_journal_titles(query, limit, *, year=None):
    """Return journal articles from Crossref's title field for a short discovery query."""
    filters = "type:journal-article"
    if year is not None:
        filters += f",from-pub-date:{year}-01-01,until-pub-date:{year}-12-31"
    return _request_rows("crossref", "", {"query.title": query, "rows": limit, "filter": filters})[:limit]


def resolve(provider, identifier):
    """Only return records whose primary identifier matches the requested value."""
    if provider not in BASE:
        raise ValueError("unknown provider")
    parsed = parse_id(identifier)
    if not parsed:
        raise ValueError("expected DOI, PMID, PMCID or ERIC accession")
    field, value = parsed
    if provider == "eric":
        if field != "eric":
            return []
        return [r for r in eric_rows("id:" + value, 1) if r["eric"] == value]
    if field == "eric":
        return []
    if provider == "europe_pmc":
        if field == "pmcid":
            query = "PMCID:" + value
        elif field == "pmid":
            query = "EXT_ID:" + value + " AND SRC:MED"
        else:
            query = 'DOI:"' + value.replace('"', '\\"') + '"'
        rows = _request_rows(provider, "/search", {"query": query, "format": "json", "pageSize": 5, "resultType": "lite"})
    elif field == "doi":
        rows = _request_rows(provider, "/" + quote(value, safe="/"), singleton=True)
    else:
        return []
    return [r for r in rows if r[field] == value]


def open_article_provider(doi):
    """Crossref can resolve exact DOIs to publisher-deposited abstracts."""
    return "crossref" if _doi(doi) else None


def read_open_article(doi):
    """Read a licensed version-of-record abstract via an exact DOI lookup."""
    doi = _doi(doi)
    if not doi:
        raise ValueError("expected DOI")
    payload = fetch_json("crossref", BASE["crossref"] + "/" + quote(doi, safe="/"))
    if payload is None:
        return []
    item = payload.get("message")
    if not isinstance(item, dict):
        raise SourceError("crossref", "invalid_response")
    if _doi(item.get("DOI")) != doi:
        raise SourceError("crossref", "identity_mismatch")
    if not isinstance(item.get("title"), list) or not isinstance(item.get("author"), list):
        raise SourceError("crossref", "attribution_unavailable")
    try:
        record = _crossref(item)
    except (TypeError, AttributeError, KeyError, IndexError):
        raise SourceError("crossref", "invalid_response") from None
    if not record:
        raise SourceError("crossref", "attribution_unavailable")
    return abstract_passages(item, record)


def read_pmc_copy(pmcid, *, expected_doi=None):
    from .catalog_literature_indexes import OAI, pmc_article_passages
    def get(url, *, headers=None):
        return fetch("pmc", url, xml=True, prefixes=[OAI], headers=headers)
    return pmc_article_passages(pmcid, get, expected_doi=expected_doi)


def read_passages(pmcid, *, expected_doi=None):
    """Read eligible article paragraphs from the public Europe PMC JATS endpoint."""
    parsed = parse_id(pmcid)
    if not parsed or parsed[0] != "pmcid":
        raise ValueError("expected PMCID")
    provider = "europe_pmc"
    pmcid = parsed[1]
    raw = fetch(provider, BASE[provider] + "/" + pmcid + "/fullTextXML", xml=True)
    if raw is None:
        raise SourceError(provider, "full_text_unavailable")
    return parse_passages(raw, pmcid, expected_doi)

def pmc_id(doi):
    """Cross-check the DOI before accepting a public PMC archive identifier."""
    endpoint = "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/"
    query = urlencode(dict(ids=doi, idtype="doi", format="json", tool="sprut-search"))
    raw = fetch("pmc", endpoint + "?" + query, prefixes=[endpoint])
    if raw is None:
        return []
    try:
        payload = json.loads(raw)
        rows = payload["records"]
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise SourceError("pmc", "invalid_response") from None
    ids = set()
    for row in rows:
        pmcid = parse_id(row.get("pmcid"))
        if (row.get("live") not in (False, "false") and pmcid and pmcid[0] == "pmcid"
                and parse_id(row.get("doi")) == ("doi", doi)):
            ids.add(pmcid[1])
    if len(ids) > 1:
        raise SourceError("pmc", "identity_mismatch")
    return list(ids)
