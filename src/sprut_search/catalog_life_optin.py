"""Owner-enabled public bibliographic fields under restricted free access terms."""
import base64
import json
import os
import re

from .source_http import SourceError


def _configuration(name, owner, docs, terms, endpoint, operation, example, gate, note):
    return dict(name=name, owner=owner, docs_url=docs, terms_url=terms, endpoint=endpoint,
                operation=operation, example=example, gate=gate, note=note)


CONFIG = {
    "kegg": _configuration(
        "KEGG", "Kanehisa Laboratories", "https://www.kegg.jp/kegg/rest/keggapi.html",
        "https://www.kegg.jp/kegg/rest/", "https://rest.kegg.jp/info/kegg", "release", "current",
        "SPRUT_KEGG_ACADEMIC",
        "Academic users may enable this for their academic use under the KEGG API terms. Reads only the global release label."),
    "gtopdb": _configuration(
        "IUPHAR/BPS Guide to PHARMACOLOGY", "IUPHAR / British Pharmacological Society",
        "https://www.guidetopharmacology.org/webServices.jsp", "https://www.guidetopharmacology.org/gtopdbAccessPolicy.jsp",
        "https://www.guidetopharmacology.org/services/refs/", "reference", "1", "SPRUT_GTOPDB_NONCOMMERCIAL",
        "Only for registered users eligible for free non-commercial access. Set the local SPRUT_GTOPDB_API_KEY and retain attribution."),
    "drugbank": _configuration(
        "DrugBank", "DrugBank", "https://go.drugbank.com/releases/help",
        "https://trust.drugbank.com/drugbank-trust-center/drugbank-terms-of-service",
        "https://go.drugbank.com/releases.json", "list_releases", "current", "SPRUT_DRUGBANK_ACADEMIC",
        "Requires an approved personal academic account permitting this use and local SPRUT_DRUGBANK_EMAIL and SPRUT_DRUGBANK_PASSWORD. "
        "The publisher currently flags academic downloads as paused. Availability of authenticated release metadata is unverified."),
    "metabolomics_workbench": _configuration(
        "Metabolomics Workbench", "UC San Diego / NMDR", "https://www.metabolomicsworkbench.org/tools/mw_rest.php",
        "https://www.metabolomicsworkbench.org/about/termsofuse.php", "https://www.metabolomicsworkbench.org/rest/study/study_id/",
        "study_record", "ST000001", "SPRUT_METABOLOMICS_PERSONAL_NONCOMMERCIAL",
        "Enable only for authorized personal, non-commercial use. Projects the public study ID and title, retains attribution, "
        "and does not grant redistribution or third-party processing rights."),
}


def _secret(name, source):
    val = os.environ.get(name, "")
    if not val:
        raise SourceError(source, "credential_required")
    if len(val) > 2048 or not val.isascii() or not val.isprintable():
        raise SourceError(source, "invalid_credential_format")
    return val


def _headers(source):
    h = {"Accept": "text/plain" if source == "kegg" else "application/json"}
    if source == "gtopdb":
        h["GTP-API-Key"] = _secret("SPRUT_GTOPDB_API_KEY", source)
    elif source == "drugbank":
        email = _secret("SPRUT_DRUGBANK_EMAIL", source)
        if ":" in email or "@" not in email:
            raise SourceError(source, "invalid_credential_format")
        password = _secret("SPRUT_DRUGBANK_PASSWORD", source)
        token = base64.b64encode(f"{email}:{password}".encode("ascii")).decode("ascii")
        h["Authorization"] = "Basic " + token
    return h


def execute(source, operation, value, limit, get):
    spec = CONFIG[source]
    if operation != spec["operation"]:
        raise ValueError("Unsupported operation")
    endpoint = spec["endpoint"]
    if source == "gtopdb" and re.fullmatch(r"[1-9][0-9]{0,9}", value):
        endpoint += value
    elif source == "metabolomics_workbench" and re.fullmatch(r"ST[0-9]{6,8}", value):
        endpoint += value + "/summary"
    elif source in {"kegg", "drugbank"} and value in {"", "current"}:
        pass
    else:
        raise ValueError("Expected the registered identifier")
    if os.environ.get(spec["gate"]) != "1":
        raise SourceError(source, "eligibility_required")
    raw = get(endpoint, headers=_headers(source))
    if raw is None or not raw.strip():
        return []
    base = dict(url=endpoint, source_url=endpoint, attribution=spec["owner"])
    try:
        if source == "kegg":
            versions = re.findall(r"(?m)^kegg[ \t]+Release[ \t]+(\d{1,4}\.\d{1,3}(?:\+/\d{2}-\d{2})?)(?=[,\s]|$)",
                                  raw.decode("utf-8"))
            version, = versions
            return [dict(base, id="kegg:" + version, title="KEGG release " + version, version=version,
                         kind="database_release", locator="KEGG info line beginning with kegg and Release")]
        data = json.loads(raw)
        if source == "drugbank":
            releases = data["releases"] if isinstance(data, dict) else data
            if not isinstance(releases, list):
                raise ValueError("Missing release list")
            versions = set()
            for row in releases:
                version = row.get("version") if isinstance(row, dict) else row
                if isinstance(version, str) and re.fullmatch(r"\d{1,4}(?:\.\d{1,4}){2}", version):
                    versions.add(version)
            if releases and not versions:
                raise ValueError("Unrecognized release schema")
            order = sorted(versions, key=lambda v: tuple(map(int, v.split("."))), reverse=True)
            return [dict(base, id="drugbank:" + v, title="DrugBank release " + v, version=v, kind="database_release",
                         locator="release list, version") for v in order[:limit]]
        if source == "gtopdb":
            if str(data["referenceId"]) != value:
                raise ValueError("Unrelated citation")
            kind, locator, title = "publication_reference", "referenceId, title", data["title"]
        else:
            if data["study_id"] != value:
                raise ValueError("Unrelated study")
            kind, locator, title = "study_metadata", "study_id, study_title", data["study_title"]
        if not isinstance(title, str) or not title.strip() or not title.isprintable() or len(title) > 500:
            raise ValueError("Invalid title")
        return [dict(base, id=source + ":" + value, title=title.strip(), kind=kind, locator=locator)]
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError) as exc:
        raise SourceError(source, "invalid_response") from exc
