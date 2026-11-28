"""Read-only repository, dataset and citation metadata. No file, asset or code downloads."""
import csv
import io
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
    if op in ("resolve", "file_manifest"):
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
        record_doi = optional_doi(r.get("doi"))
        concept_doi = optional_doi(r.get("conceptdoi"))
        version_doi = record_doi if record_doi == "10.5281/zenodo." + ident and record_doi != concept_doi else None
        release = dict(version=m.get("version"), version_doi=version_doi, concept_doi=concept_doi)
        landing = "https://zenodo.org/records/" + ident
        if op == "file_manifest":
            for f in (r.get("files") or [])[:limit]:
                file_id = str(f.get("id") or "")
                if not re.fullmatch(r"[a-zA-Z0-9-]{1,64}", file_id) or not f.get("key"):
                    continue
                out.append(card(ident + "#" + file_id, f["key"], landing, "file_manifest_entry",
                                size_bytes=f.get("size"), checksum=f.get("checksum"), file_access=m.get("access_right"),
                                record_license=(m.get("license") or {}).get("id"), **release))
            continue
        relations = []
        if record_doi and record_doi not in (version_doi, concept_doi):
            # A depositor can supply an existing DOI. It does not establish a Zenodo release identity.
            relations.append(dict(type="associated_doi", id=record_doi))
        if concept_doi:
            relations.append(dict(type="is_version_of", id=concept_doi))
        for related in m.get("related_identifiers") or []:
            d = optional_doi(related.get("identifier"))
            if related.get("scheme") == "doi" and d and related.get("relation"):
                relations.append(dict(type=related["relation"], id=d))
                if len(relations) == 10:
                    break
        out.append(card(ident, m["title"], landing, typ.get("type") or "research_object",
                        doi=version_doi, year=year(m.get("publication_date")), relations=relations or None, **release))
    return out


def hal(op, value, limit, get):
    criterion = value
    target = revision = None
    if op == "resolve":
        require(r"[a-z][a-z0-9-]{0,45}-\d{6,12}(?:v[1-9]\d*)?", value, "HAL record ID, optionally versioned")
        target, _, revision = value.rpartition("v") if re.search(r"v\d+$", value) else (value, "", "")
        criterion = f'halId_s:"{target}"'
        if revision:
            criterion += " AND version_i:" + revision
    r = data(get, url(HAL, q=criterion, rows=limit, wt="json", fl="halId_s,title_s,doiId_s,producedDateY_i,version_i,docType_s"))
    if r is None:
        return []
    out = []
    for x in r["response"]["docs"][:limit]:
        ident = x["halId_s"]
        version = str(x["version_i"]) if x.get("version_i") else None
        if target and (target != ident or (revision and revision != version)):
            continue
        native = ident + "v" + version if version else ident
        typ = x.get("docType_s")
        related = optional_doi(x.get("doiId_s"))
        out.append(card(native, x["title_s"][0], "https://hal.science/" + quote(native, safe=""),
                        {"THESE":"thesis", "HDR":"habilitation", "COMM":"conference_paper",
                         "POSTER":"poster", "SOFTWARE":"software", "REPORT":"report"}.get(typ, "publication"),
                        year=x.get("producedDateY_i"), version=version, provider_type=typ,
                        relations=[dict(type="associated_doi", id=related)] if related else None))
    return out


def dataverse(op, value, limit, get):
    if op in ("resolve", "file_manifest"):
        handle, separator, pin = value.partition("#")
        target = doi(handle)
        label = require(r"[1-9]\d*\.\d+", pin, "published Dataverse version (e.g. 1.0)") if separator else ":latest-published"
        r = data(get, url(DATAVERSE + "datasets/:persistentId/versions/" + label, persistentId="doi:" + target))
        if r is None:
            return []
        m = r["data"]
        if optional_doi(m.get("datasetPersistentId")) != target or m.get("versionState") != "RELEASED":
            return []
        version = f"{m['versionNumber']}.{m['versionMinorNumber']}"
        if separator and version != pin:
            return []
        landing = url("https://dataverse.harvard.edu/dataset.xhtml", persistentId="doi:" + target, version=version)
        if op == "file_manifest":
            out = []
            for member in (m.get("files") or [])[:limit]:
                f = member.get("dataFile") or {}
                if type(f.get("id")) is not int or not member.get("label"):
                    continue
                cs = f.get("checksum") or {}
                out.append(card(target + "#" + version + "/" + str(f["id"]), member["label"], landing,
                                "file_manifest_entry", version=version, dataset_doi=target,
                                size_bytes=f.get("filesize"), restricted=member.get("restricted"),
                                checksum=cs["type"].lower() + ":" + cs["value"] if cs.get("type") and cs.get("value") else None,
                                record_license=(m.get("license") or {}).get("rightsIdentifier")))
            return out
        title = next((f["value"] for f in m["metadataBlocks"]["citation"]["fields"] if f["typeName"] == "title"), None)
        return [card(target, title, landing, "dataset", doi=target, year=year(m.get("releaseTime")), version=version)]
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
    endpoint = url(OC + op + "/doi:" + quote(d, safe="/"), format="csv")
    raw = get(endpoint, headers={"Accept": "text/csv"})
    if raw is None:
        return []
    # The API has no page-size parameter. CSV avoids repeating field names on
    # every edge of heavily cited works; transport limits apply to the whole body.
    out = []
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        fields = reader.fieldnames or []
        if any(fields.count(key) != 1 for key in ("oci", "citing", "cited")):
            raise ValueError("Unrecognized citation table")
        for edge in reader:
            if None in edge or any(v is None for v in edge.values()):
                raise ValueError("Incomplete citation row")
            citing = {s[4:].lower() for s in edge["citing"].split() if s.lower().startswith("doi:")}
            cited = {s[4:].lower() for s in edge["cited"].split() if s.lower().startswith("doi:")}
            if d not in (citing if op == "references" else cited):
                continue
            ident = require(r"\d+-\d+", edge["oci"], "Open Citation Identifier")
            # A citation can identify the opposite work only by its OpenCitations Meta ID.
            out.append(card(ident, edge["citing"] + " → " + edge["cited"],
                            "https://w3id.org/oc/index/ci/" + ident, "citation", attribution="OpenCitations",
                            citing=edge["citing"], cited=edge["cited"]))
            if len(out) == limit:
                break
    except csv.Error as exc:
        raise SourceError("opencitations", "invalid_response") from exc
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
    landing = safe_link(best.get("url_for_landing_page"))
    return [card(d, r["title"], landing or link_doi(d), doi=d, year=year(r.get("published_date")),
                 locator="oa_status=" + str(r.get("oa_status") or "unknown"),
                 version=best.get("version") if landing else None,
                 oa_location=dict(url=landing, version=best.get("version"), host_type=best.get("host_type"),
                                  reported_license=best.get("license")) if landing and r.get("is_oa") is not False else None,
                 attribution="Unpaywall")]
