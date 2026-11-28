"""Small transport-independent projections for the literature catalog."""
import json
import re
from urllib.parse import quote, urlencode, urlsplit
from xml.etree import ElementTree as ET

from .records import parse_id
from .source_fields import _text, _year
from .source_http import SourceError


def doi(value):
    parsed = parse_id(value)
    if not parsed or parsed[0] != "doi" or any(s in (".", "..") for s in parsed[1].split("/")):
        raise ValueError("Expected a DOI")
    return parsed[1]


def optional_doi(value):
    try:
        return doi(value)
    except ValueError:
        return None


def require(pattern, value, label):
    if not re.fullmatch(pattern, value, flags=re.ASCII):
        raise ValueError("Expected " + label)
    return value


def link_doi(value):
    return "https://doi.org/" + quote(value, safe="/")


def url(base, **args):
    return base + "?" + urlencode(args)


def data(get, endpoint, **kw):
    raw = get(endpoint, **kw)
    if raw is None:
        return None
    return json.loads(raw)


def xml(raw, source):
    if len(raw) > 5_000_000 or b"\x00" in raw or re.search(br"<!ENTITY|<!DOCTYPE[^>]*\[", raw, re.I):
        raise SourceError(source, "invalid_xml")
    return ET.fromstring(raw)


def card(identifier, title, address, kind="publication", **extras):
    name = _text(title)
    if not identifier or not name or not isinstance(address, str) or not address.startswith("https://"):
        raise ValueError("Incomplete public record")
    return dict(id=str(identifier), title=name, url=address, kind=kind,
                **{k: v for k, v in extras.items() if v not in (None, "")})


def safe_link(value):
    if not isinstance(value, str):
        return None
    u = urlsplit(value)
    if u.scheme == "https" and u.hostname and not u.username and not u.password and not u.query:
        return value
    return None


def year(date):
    m = re.search(r"\b(?:1[5-9]|20)\d{2}\b", str(date or ""))
    return _year(m[0]) if m else None


def passage_in_scope(item):
    return not (re.search(r"method|procedure|protocol|materials?|experimental setup", item.get("section") or "", re.I)
                or re.search(r"\b[ACGTUNacgtun]{16,}\b", item["text"]))


def located_passage(source, pmcid, locator, candidates, article_url):
    """Project one verified JATS passage, preserving its locator, attribution and license."""
    for item in candidates:
        if item.get("locator") != locator:
            continue
        grant = item.get("license_url") or ""
        if (not re.fullmatch(r"https://creativecommons\.org/(?:licenses/by/(?:[1-4]\.0|2\.5)|publicdomain/zero/1\.0)/", grant)
                or not item.get("attribution")):
            raise SourceError(source, "rights_unknown")
        if not passage_in_scope(item):
            raise SourceError(source, "passage_out_of_scope")
        anchor = urlsplit(item["url"]).fragment
        address = article_url + ("#" + anchor if anchor else "")
        return [card(pmcid, item.get("section") or pmcid, address, "passage", locator=locator,
                     text=item["text"], attribution=item["attribution"], license_url=grant, version=item.get("version"),
                     table=item.get("table"))]
    return []
