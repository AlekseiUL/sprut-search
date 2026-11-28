"""Bounded metadata projections for archive indexes, releases and patents."""
import json
import os
import re
from urllib.parse import urlsplit

from .catalog_literature_common import card, data, optional_doi, require, url, xml, year
from .catalog_public_records import CC0, IDENTIFY
from .source_http import SourceError

CRAWL = "https://index.commoncrawl.org/CC-MAIN-2024-10-index"
OAI = "https://zenodo.org/oai2d"
FDA = "https://api.fda.gov/download.json"
OPS = "https://ops.epo.org/3.2/rest-services/published-data/publication/epodoc"
USPTO = "https://api.uspto.gov/api/v1/patent/applications"
OAI_NS = "{http://www.openarchives.org/OAI/2.0/}"
DC = "{http://purl.org/dc/elements/1.1/}"


def _known_url(value):
    u = urlsplit(value)
    host = u.hostname or ""
    invalid = (u.scheme not in ("https", "http") or u.username is not None or u.port is not None
               or u.query or u.fragment or any(c.isspace() or ord(c) < 32 for c in value)
               or bool(re.search(r"[*\\?#]", value))
               or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,63}", host, re.ASCII)
               or host.rsplit(".", 1)[-1] in {"localhost", "local", "internal", "onion", "invalid", "test"})
    if invalid:
        raise ValueError("Expected an exact public URL without credentials, wildcard, query or fragment")
    return u.scheme, host, u.path or "/"


def common_crawl(operation, value, limit, get):
    target = _known_url(value)
    scheme, host, path = target
    canonical = f"{scheme}://{host}{path}"
    endpoint = url(CRAWL, url=canonical, matchType="exact", output="json", filter="=url:" + canonical,
                   fl="timestamp,url,status", limit=limit)
    raw = get(endpoint, headers=IDENTIFY)
    rows = []
    for line in (raw or b"").splitlines():
        item = json.loads(line)
        if _known_url(item["url"]) != target:
            continue
        date = require(r"[0-9]{14}", item["timestamp"], "a CDX timestamp")
        status = require(r"[0-9]{3}", str(item["status"]), "a recorded HTTP status")
        locator = f"CC-MAIN-2024-10 / {date} UTC / HTTP {status}"
        rows.append(card(date + ":" + item["url"], f"Capture of {item['url']}", endpoint,
                         "web_capture_index", locator=locator, year=year(date[:4])))
        if len(rows) >= limit:
            break
    return rows


def zenodo_oai(operation, value, limit, get):
    ident = require(r"oai:zenodo.org:[1-9][0-9]{0,12}", value, "a Zenodo OAI identifier")
    raw = get(url(OAI, verb="GetRecord", metadataPrefix="oai_dc", identifier=ident),
              headers={**IDENTIFY, "Accept": "application/xml"})
    if raw is None:
        return []
    root = xml(raw, "zenodo_oai")
    error = root.find(OAI_NS + "error")
    if error is not None:
        if error.get("code") == "idDoesNotExist":
            return []
        raise SourceError("zenodo_oai", "oai_error")
    record = root.find(f"{OAI_NS}GetRecord/{OAI_NS}record")
    header = record.find(OAI_NS + "header") if record is not None else None
    if header is None or header.findtext(OAI_NS + "identifier") != ident:
        raise ValueError("Mismatched OAI record")
    if header.get("status") == "deleted":
        return []
    meta = record.find(OAI_NS + "metadata")
    identifiers = meta.findall(".//" + DC + "identifier")
    doi = next((optional_doi(node.text) for node in identifiers if (node.text or "").startswith("https://doi.org/")), None)
    return [card(ident, meta.findtext(".//" + DC + "title"), "https://zenodo.org/records/" + ident.rsplit(":", 1)[1],
                 "repository_record", locator="GetRecord / metadata / oai_dc",
                 year=year(meta.findtext(".//" + DC + "date")), doi=doi, license_url=CC0)]


def openfda(operation, value, limit, get):
    require(r"[a-z]+/[a-z0-9_]+", value, "an openFDA dataset name")
    manifest = data(get, FDA)
    if manifest is None:
        return []
    area, dataset = value.split("/")
    entry = manifest["results"].get(area, {}).get(dataset)
    if entry is None:
        return []
    stamp = require(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", entry["export_date"], "a release date")
    count = entry["total_records"]
    if type(count) != int or count < 0:
        raise ValueError("Invalid manifest record count")
    return [card(value, "openFDA " + value + " download release", FDA, "dataset_release", version=stamp,
                 locator=f"/results/{value}", value=count, unit="records", period=stamp,
                 attribution="U.S. Food and Drug Administration, openFDA")]


def _credential(variable, source):
    token = os.environ.get(variable, "").strip()
    if not token:
        raise SourceError(source, "credential_required")
    if not re.fullmatch(r"[!-~]{1,4096}", token):
        raise SourceError(source, "invalid_credential_format")
    return token


def epo_ops(operation, value, limit, get):
    epodoc = require(r"EP[0-9]{7,9}\.[A-Z][0-9]", value, "an EP publication with kind code, e.g. EP1000000.A1")
    token = _credential("SPRUT_EPO_OPS_ACCESS_TOKEN", "epo_ops")
    endpoint = f"{OPS}/{epodoc}/biblio"
    raw = get(endpoint, headers={"Authorization": "Bearer " + token, "Accept": "application/xml"})
    if raw is None:
        return []
    root = xml(raw, "epo_ops")
    for doc in root.findall(".//{*}exchange-document"):
        key = (doc.get("country") or "") + (doc.get("doc-number") or "") + "." + (doc.get("kind") or "")
        if key == epodoc:
            titles = doc.findall(".//{*}invention-title")
            title = next((e for e in titles if e.get("lang") == "en"), titles[0] if titles else None)
            return [card(key, "".join(title.itertext()) if title is not None else "", endpoint,
                         "patent_publication", locator="exchange-document / bibliographic-data / invention-title")]
    raise ValueError("Mismatched OPS publication")


def uspto(operation, value, limit, get):
    ident = require(r"[0-9]{8}", value, "an eight-digit U.S. patent application number")
    key = _credential("SPRUT_USPTO_API_KEY", "uspto")
    endpoint = f"{USPTO}/{ident}/meta-data"
    result = data(get, endpoint, headers={"X-API-KEY": key})
    if result is None:
        return []
    rows = []
    for item in result["patentFileWrapperDataBag"]:
        if item.get("applicationNumberText") != ident:
            raise ValueError("Mismatched USPTO application")
        meta = item["applicationMetaData"]
        rows.append(card(ident, meta["inventionTitle"], endpoint,
                         "patent_application", year=year(meta.get("filingDate")),
                         locator="applicationMetaData.inventionTitle"))
    return rows[:limit]
