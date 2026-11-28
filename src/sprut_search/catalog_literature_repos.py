"""Read-only repository, dataset and citation metadata. No file, asset or code downloads."""
import os
import re
from urllib.parse import quote

from .catalog_literature_common import card, data, doi, link_doi, optional_doi, require, safe_link, url, xml, year
from .source_http import SourceError

ZENODO = "https://zenodo.org/api/records"
HAL = "https://api.archives-ouvertes.fr/search/"
DATAVERSE = "https://dataverse.harvard.edu/api/"
RE3 = "https://www.re3data.org/api/v40/"
GH = "https://api.github.com/"
SH = "https://archive.softwareheritage.org/api/1/"
OC = "https://api.opencitations.net/index/v2/"
UNPAYWALL = "https://api.unpaywall.org/v2/"


def zenodo(op, value, limit, get):
    if op == "resolve":
        target = require(r"[1-9]\d{0,14}", value, "Zenodo record number")
        r = data(get, ZENODO + "/" + target)
        rows = [r] if r and str(r["id"]) == target else []
    else:
        p = data(get, url(ZENODO, q=value, size=limit))
        rows = p["hits"]["hits"] if p is not None else []
    out = []
    for r in rows[:limit]:
        m = r["metadata"]
        ident = require(r"[1-9]\d*", str(r["id"]), "record number")
        typ = m.get("resource_type") or {}
        version_doi = optional_doi(r.get("doi"))
        concept_doi = optional_doi(r.get("conceptdoi"))
        out.append(card(ident, m["title"], "https://zenodo.org/records/" + ident,
                        typ.get("type") or "research_object", doi=version_doi, concept_doi=concept_doi,
                        version_doi=version_doi if version_doi != concept_doi else None,
                        version=m.get("version"), year=year(m.get("publication_date"))))
    return out


def hal(op, value, limit, get):
    criterion = value
    if op == "resolve":
        require(r"[a-z][a-z0-9-]{0,45}-\d{6,12}", value, "HAL record ID")
        criterion = f'halId_s:"{value}"'
    r = data(get, url(HAL, q=criterion, rows=limit, wt="json", fl="halId_s,title_s,doiId_s,producedDateY_i,version_i"))
    if r is None:
        return []
    out = []
    for x in r["response"]["docs"][:limit]:
        ident = x["halId_s"]
        if op == "resolve" and value != ident:
            continue
        out.append(card(ident, x["title_s"][0], "https://hal.science/" + quote(ident, safe=""),
                        doi=optional_doi(x.get("doiId_s")), year=x.get("producedDateY_i"),
                        version=str(x["version_i"]) if x.get("version_i") else None))
    return out


def dataverse(op, value, limit, get):
    if op == "resolve":
        target = doi(value)
        r = data(get, url(DATAVERSE + "datasets/:persistentId/versions/:latest-published", persistentId="doi:" + target))
        if r is None:
            return []
        m = r["data"]
        if optional_doi(m.get("datasetPersistentId")) != target or m.get("versionState") != "RELEASED":
            return []
        title = next((f["value"] for f in m["metadataBlocks"]["citation"]["fields"] if f["typeName"] == "title"), None)
        return [card(target, title, link_doi(target), "dataset", doi=target,
                     year=year(m.get("releaseTime")), version=f"{m['versionNumber']}.{m['versionMinorNumber']}")]
    r = data(get, url(DATAVERSE + "search", q=value, type="dataset", per_page=limit, sort="score", order="desc"))
    if r is None:
        return []
    out = []
    for x in r["data"]["items"][:limit]:
        d = optional_doi(x.get("global_id"))
        if x.get("type") == "dataset" and d:
            out.append(card(d, x["name"], link_doi(d), "dataset", doi=d, year=year(x.get("published_at")),
                            version=f"{x['majorVersion']}.{x['minorVersion']}" if "majorVersion" in x else None))
    return out


def re3data(op, value, limit, get):
    if op == "resolve":
        require(r"r3d\d{9}", value, "re3data repository ID")
        raw = get(RE3 + "repository/" + value)
        if raw is None:
            return []
        r = xml(raw, "re3data").find("{*}repository")
        if r is None or r.findtext("{*}identifiers/{*}re3data") != value:
            return []
        return [card(value, r.findtext("{*}repositoryName"), "https://www.re3data.org/repository/" + value,
                     "repository", doi=optional_doi(r.findtext("{*}identifiers/{*}doi")), attribution="re3data")]
    raw = get(url(RE3 + "repositories", query=value))
    if raw is None:
        return []
    root = xml(raw, "re3data")
    if root.tag != "list":
        raise SourceError("re3data", "invalid_response")
    out = []
    for r in list(root)[:limit]:
        ident = require(r"r3d\d{9}", r.findtext("id", ""), "re3data repository ID")
        out.append(card(ident, r.findtext("name"), "https://www.re3data.org/repository/" + ident,
                        "repository", doi=optional_doi(r.findtext("doi")), attribution="re3data"))
    return out


def github(op, value, limit, get):
    if op == "search":
        r = data(get, url(GH + "search/repositories", q=value, per_page=limit))
        rows = r["items"] if r is not None else []
    else:
        repo = require(r"[A-Za-z0-9][\w.-]{0,50}/[A-Za-z0-9_][\w.-]{0,99}", value, "owner/repository")
        if op == "latest_release":
            r = data(get, GH + "repos/" + repo + "/releases/latest")
            if r is None:
                return []
            # Recheck server-side repository identity and tag before citing a version.
            tag = r["tag_name"]
            prefix = f"https://github.com/{repo}/releases/tag/"
            address = r["html_url"]
            if (address[:len(prefix)].casefold() != prefix.casefold()
                    or address[len(prefix):] != quote(tag, safe="/") or r.get("draft")):
                return []
            return [card(str(r["id"]), r.get("name") or tag, r["html_url"], "software_release",
                         version=tag, year=year(r.get("published_at")))]
        r = data(get, GH + "repos/" + repo)
        rows = [r] if r and r["full_name"].casefold() == repo.casefold() else []
    out = []
    for r in rows[:limit]:
        if r.get("private") is False:
            name = r["full_name"]
            spdx = (r.get("license") or {}).get("spdx_id")
            out.append(card(name, name, "https://github.com/" + quote(name, safe="/"), "software_repository",
                            year=year(r.get("created_at")), license_spdx=spdx if spdx != "NOASSERTION" else None))
    return out


def opencitations(op, value, limit, get):
    d = doi(value)
    r = data(get, OC + op + "/doi:" + quote(d, safe="/"))
    if r is None:
        return []
    out = []
    for edge in r:
        citing = {s[4:].lower() for s in edge["citing"].split() if s.lower().startswith("doi:")}
        cited = {s[4:].lower() for s in edge["cited"].split() if s.lower().startswith("doi:")}
        if d not in (citing if op == "references" else cited):
            continue
        ident = require(r"\d+-\d+", edge["oci"], "Open Citation Identifier")
        # An endpoint may return OpenCitations Meta IDs without a DOI on one side.
        out.append(card(ident, edge["citing"] + " → " + edge["cited"],
                        "https://w3id.org/oc/index/ci/" + ident, "citation", attribution="OpenCitations"))
        if len(out) == limit:
            break
    return out


def heritage(op, value, limit, get):
    if op == "resolve":
        ident = require(r"swh:1:(?:dir|rev|rel|snp|cnt):[a-f0-9]{40}", value, "core SWHID")
        r = data(get, SH + "resolve/" + ident + "/")
        kind, digest = ident.split(":")[2:]
        kinds = {"dir": "directory", "rev": "revision", "rel": "release", "snp": "snapshot", "cnt": "content"}
        if not r or r.get("object_id") != digest or r.get("object_type") != kinds[kind]:
            return []
        return [card(ident, r["object_type"] + " " + ident, "https://archive.softwareheritage.org/" + ident,
                     "software_archive_object")]
    r = data(get, url(SH + "origin/search/" + quote(value, safe="") + "/", limit=limit))
    if r is None:
        return []
    out = []
    for x in r[:limit]:
        origin = safe_link(x["url"])
        if origin:
            out.append(card(origin, origin, url("https://archive.softwareheritage.org/browse/origin/", origin_url=origin),
                            "software_origin", year=year(x.get("last_visit_date"))))
    return out


def unpaywall(value, get):
    d = doi(value)
    email = os.getenv("SPRUT_UNPAYWALL_EMAIL") or ""
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise SourceError("unpaywall", "contact_required")
    r = data(get, url(UNPAYWALL + quote(d, safe="/"), email=email))
    if not r or optional_doi(r.get("doi")) != d:
        return []
    best = r.get("best_oa_location") or {}
    landing = safe_link(best.get("url_for_landing_page")) or link_doi(d)
    return [card(d, r["title"], landing, doi=d, year=year(r.get("published_date")),
                 locator="oa_status=" + str(r.get("oa_status") or "unknown"), attribution="Unpaywall")]
