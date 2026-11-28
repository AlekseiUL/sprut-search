"""Bibliographic field projection shared by public indexes."""

import html
import re
from urllib.parse import quote

from .records import parse_id


_MARKUP = re.compile(r"</?(?:[a-z]+:)?(?:i|b|em|strong|sub|sup|italic|bold|scp|sc|title|p)\b[^<>]*>", re.I)
_DANGEROUS_CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


def _text(value, max_chars=1200):
    if not isinstance(value, str):
        return ""
    value = _DANGEROUS_CONTROLS.sub("", html.unescape(_MARKUP.sub("", value)))
    return " ".join(value.split())[:max_chars]


def _doi(value):
    parsed = parse_id(value)
    return parsed[1] if parsed and parsed[0] == "doi" else None


def _doi_url(doi):
    return "https://doi.org/" + quote(doi, safe="/")


def _year(value):
    value = str(value)
    return int(value) if re.fullmatch(r"[12][0-9]{3}", value) else None


def _base(provider, title, doi, url, source_url):
    return {
        "provider": provider, "title": _text(title), "doi": doi, "pmid": None,
        "pmcid": None, "year": None, "authors": [], "kind": "publication",
        "url": url, "source_url": source_url, "open_access": None,
        "relations": [], "integrity": "unknown", "version": None,
    }


def _name(person):
    given = person.get("given") or person.get("givenName")
    family = person.get("family") or person.get("familyName")
    return _text(" ".join(v for v in (given, family) if isinstance(v, str)) or person.get("name"), 160)


def _types(record, labels):
    labels = {str(t).lower().strip() for t in labels if t}
    title = record["title"].lower()
    if "retracted publication" in labels or title.startswith(("[retracted]", "retracted:", "retracted article:")):
        record["integrity"] = "retracted"
    elif "withdrawn" in labels or title.startswith(("withdrawn:", "[withdrawn]")):
        record["integrity"] = "withdrawn"
    elif "expression of concern" in labels or title.startswith(("expression of concern:", "editorial expression of concern")):
        record["integrity"] = "expression_of_concern"
    elif "retraction of publication" in labels or title.startswith(("retraction:", "retraction note:", "retraction notice:", "retraction notice to ")):
        record.update(kind="retraction", integrity="retraction_notice")
    elif labels & {"correction", "published erratum"} or title.startswith(("correction:", "erratum:", "corrigendum:", "author correction:")):
        record.update(kind="correction", integrity="correction_notice")
    elif "corrected" in labels:
        record["integrity"] = "corrected"
    elif labels & {"review", "systematic review", "meta-analysis"}:
        record["kind"] = "review"
    elif labels & {"component", "supplementary-material"} or title.startswith(
        ("supplementary material to ", "supplementary material for ", "supporting information for ")
    ):
        record["kind"] = "other"
    elif labels & {"posted-content", "preprint"}:
        record["kind"] = "preprint"
    elif "dataset" in labels:
        record["kind"] = "dataset"
    elif "software" in labels:
        record["kind"] = "software"
