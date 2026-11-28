"""Public registration, bibliography and knowledge graph metadata."""
from urllib.parse import quote

from .catalog_literature_common import card, data, optional_doi, require, url, xml, year
from .source_http import SourceError

TRIALS = "https://clinicaltrials.gov/api/v2/studies"
NASA = "https://ntrs.nasa.gov/api/citations"
INSPIRE = "https://inspirehep.net/api/literature"
WIKI = "https://www.wikidata.org/w/api.php"
OPENLIB = "https://openlibrary.org"
DBLP = "https://dblp.org"
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
IDENTIFY = {"User-Agent": "SPRUT-Search/0.1 (https://github.com/AlekseiUL/sprut-search)"}


def _items(obj, name, exact):
    if obj is None:
        return []
    return [obj] if exact else obj[name]


def _identity(actual, requested):
    if requested and actual != requested:
        raise ValueError("Provider returned a different record")


def _trial_results(nct, get):
    require(r"NCT[0-9]{8}", nct, "an NCT ID")
    # Request outcome headings only so the count never requires group measurements,
    # participant-level data, narrative descriptions or attached files.
    fields = "NCTId,BriefTitle,HasResults,ResultsFirstPostDate,ResultsFirstSubmitDate,OutcomeMeasureTitle"
    record = data(get, url(TRIALS + "/" + nct, fields=fields))
    if record is None:
        return []
    protocol = record["protocolSection"]
    identity = protocol["identificationModule"]
    _identity(identity["nctId"], nct)
    posted = record["hasResults"]
    if type(posted) is not bool:
        raise ValueError("Missing registry results flag")
    outcomes = record.get("resultsSection", {}).get("outcomeMeasuresModule", {}).get("outcomeMeasures", [])
    if not isinstance(outcomes, list) or any(not isinstance(item, dict) or not item.get("title") for item in outcomes):
        raise ValueError("Invalid registered outcome headings")
    status = protocol.get("statusModule", {})
    first_posted = status.get("resultsFirstPostDateStruct", {}).get("date")
    if not posted and (outcomes or first_posted):
        raise ValueError("Inconsistent registry results flag")
    return [card(nct, identity["briefTitle"], "https://clinicaltrials.gov/study/" + nct + "?tab=results",
                 "study_results_summary", has_results=posted, value=len(outcomes), unit="posted outcome measures",
                 results_first_submitted=status.get("resultsFirstSubmitDate"), results_first_posted=first_posted,
                 locator="hasResults; resultsSection.outcomeMeasuresModule.outcomeMeasures; protocolSection.statusModule",
                 attribution="ClinicalTrials.gov, U.S. National Library of Medicine")]


def clinicaltrials(operation, value, limit, get):
    if operation == "results_status":
        return _trial_results(value, get)
    exact = operation == "resolve"
    args = {"fields": "NCTId,BriefTitle,LastUpdatePostDate"}
    endpoint = TRIALS
    if exact:
        require(r"NCT[0-9]{8}", value, "an NCT ID")
        endpoint += "/" + value
    else:
        args.update({"query.term": value, "pageSize": limit})
    obj = data(get, url(endpoint, **args))
    rows = []
    for item in _items(obj, "studies", exact)[:limit]:
        protocol = item["protocolSection"]
        ident = protocol["identificationModule"]
        nct = require(r"NCT[0-9]{8}", ident["nctId"], "an NCT ID")
        _identity(nct, value if exact else None)
        date = protocol.get("statusModule", {}).get("lastUpdatePostDateStruct", {}).get("date")
        rows.append(card(nct, ident["briefTitle"], "https://clinicaltrials.gov/study/" + nct,
                         "study_registration", version=date,
                         locator="protocolSection.identificationModule",
                         attribution="ClinicalTrials.gov, U.S. National Library of Medicine"))
    return rows


def nasa(operation, value, limit, get):
    exact = operation == "resolve"
    if exact:
        endpoint = NASA + "/" + require(r"[0-9]{7,15}", value, "an NTRS citation number")
    else:
        endpoint = url(NASA + "/search", q=value, **{"page.size": limit})
    rows = []
    for item in _items(data(get, endpoint), "results", exact)[:limit]:
        ident = require(r"[0-9]{7,15}", str(item["id"]), "an NTRS citation number")
        _identity(ident, value if exact else None)
        pubs = item.get("publications") or []
        date = next((p.get("publicationDate") for p in pubs if p.get("publicationDate")), None)
        rows.append(card(ident, item["title"], "https://ntrs.nasa.gov/citations/" + ident,
                         "technical_report_record", year=year(date)))
    return rows


def inspire(operation, value, limit, get):
    # INSPIRE's fields projection applies to searches. A recid query also keeps
    # large collaborations' complete author lists out of the single-record request.
    exact = operation == "resolve"
    query = "recid:" + require(r"[1-9][0-9]{0,9}", value, "an INSPIRE record number") if exact else value
    result = data(get, url(INSPIRE, q=query, size=1 if exact else limit,
                           fields="control_number,titles,dois,publication_info"))
    rows = []
    for item in (result["hits"]["hits"] if result is not None else [])[:limit]:
        meta = item["metadata"]
        ident = require(r"[1-9][0-9]{0,9}", str(meta["control_number"]), "an INSPIRE record number")
        _identity(ident, value if exact else None)
        dois = meta.get("dois") or [{}]
        pubs = meta.get("publication_info") or [{}]
        rows.append(card(ident, meta["titles"][0]["title"], "https://inspirehep.net/literature/" + ident,
                         doi=optional_doi(dois[0].get("value")), year=year(pubs[0].get("year"))))
    return rows


def wikidata(operation, value, limit, get):
    exact = operation == "resolve"
    if exact:
        require(r"Q[1-9][0-9]{0,12}", value, "a Wikidata item QID")
        args = dict(action="wbgetentities", ids=value, props="labels", languages="en", languagefallback=1)
    else:
        args = dict(action="wbsearchentities", search=value, language="en", type="item", limit=limit)
    obj = data(get, url(WIKI, **args, format="json"), headers=IDENTIFY)
    if obj is None:
        return []
    if "error" in obj:
        raise SourceError("wikidata", "invalid_response")
    rows = []
    for item in (obj["entities"].values() if exact else obj["search"]):
        if "missing" in item:
            continue
        ident = require(r"Q[1-9][0-9]{0,12}", item["id"], "a Wikidata item QID")
        _identity(ident, value if exact else None)
        label = item.get("labels", {}).get("en", {}).get("value") if exact else item.get("label")
        # A valid QID may have no English label. Keep that limitation explicit.
        rows.append(card(ident, label or f"{ident} (English label unavailable)", "https://www.wikidata.org/wiki/" + ident,
                         "knowledge_graph_item", license_url=CC0))
    return rows[:limit]


def open_library(operation, value, limit, get):
    exact = operation == "resolve"
    if exact:
        endpoint = OPENLIB + "/works/" + require(r"OL[1-9][0-9]{0,11}W", value, "an Open Library work ID") + ".json"
    else:
        endpoint = url(OPENLIB + "/search.json", q=value, fields="key,title,first_publish_year", limit=limit)
    rows = []
    for item in _items(data(get, endpoint, headers=IDENTIFY), "docs", exact)[:limit]:
        key = require(r"/works/OL[1-9][0-9]{0,11}W", item["key"], "an Open Library work key")
        ident = key.rsplit("/", 1)[1]
        _identity(ident, value if exact else None)
        rows.append(card(ident, item["title"], OPENLIB + key, "book_work",
                         year=year(item.get("first_publish_year") or item.get("first_publish_date"))))
    return rows


def _dblp_key(value):
    if any(part in (".", "..") for part in value.split("/")):
        raise ValueError("Expected a dblp publication key")
    return require(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_()+.,-]+){1,5}", value, "a dblp publication key")


def dblp(operation, value, limit, get):
    def fetch(endpoint, **kwargs):
        raw = get(endpoint, **kwargs)
        if raw and b"<html" in raw[:600].lower():
            raise SourceError("dblp", "html_instead_of_metadata")
        return raw

    if operation == "resolve":
        key = _dblp_key(value)
        endpoint = DBLP + "/rec/" + quote(key, safe="/") + ".xml"
        raw = fetch(endpoint, headers={**IDENTIFY, "Accept": "application/xml"})
        if raw is None:
            return []
        root = xml(raw, "dblp")
        node = root.find("./*[@key]") if root.tag == "dblp" else root
        if node is None or node.get("key") != key:
            raise ValueError("Mismatched dblp record")
        title = node.find("title")
        ident = next((e.text.split("doi.org/", 1)[1] for e in node.findall("ee")
                      if (e.text or "").startswith("https://doi.org/")), None)
        return [card(key, "".join(title.itertext()) if title is not None else "",
                     DBLP + "/rec/" + quote(key, safe="/"), year=year(node.findtext("year")),
                     doi=optional_doi(ident), license_url=CC0)]
    obj = data(fetch, url(DBLP + "/search/publ/api", q=value, h=limit, format="json"), headers=IDENTIFY)
    rows = []
    for hit in (obj["result"]["hits"].get("hit", []) if obj is not None else [])[:limit]:
        info = hit["info"]
        key = _dblp_key(info["key"])
        rows.append(card(key, info["title"], DBLP + "/rec/" + quote(key, safe="/"), year=year(info.get("year")),
                         doi=optional_doi(info.get("doi")), license_url=CC0))
    return rows
