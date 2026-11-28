"""Bounded lookup of database, archive and software metadata from named publishers."""
import json
import re
from html.parser import HTMLParser
from urllib.parse import quote

from .catalog_life_data import ARCHIVES, EBI_DOMAINS, LIMITED, NCBI_DOMAINS, PREFIXES, PUBLIC, REUSE_NOTES, RIGHTS, SPECS, VERIFIED
from . import catalog_life_optin
from .records import parse_id
from .source_http import SourceError


CHECKED = "2026-11-28"
EVIDENCE = "docs/checks/life-catalog.json"
IDENTIFIERS = {
    "index_metadata": "Owner's Entrez database name or EBI Search domain ID",
    "release": "Provider release, date or published dataset version",
    "list_releases": "Provider version label or archive date",
    "build_metadata": "BioThings data build version",
    "catalog_metadata": "Named public directory",
    "software_release": "Publisher-tagged software version",
    "release_record": "Versioned deposit DOI",
    "collection_record": "UC San Diego Library collection ID",
    "service_metadata": "Named OpenAPI service contract and version",
    "directory_record": "Bioregistry namespace prefix",
}

BASES = {key: [spec["endpoint"].split("?")[0]] for key, spec in SPECS.items()}
ENTRIES = {}
for key, spec in SPECS.items():
    fields = ["id", "title", "url", "source_url", "locator", "kind", "attribution"]
    if spec["kind"] in {"database_release", "archive_release", "dataset_release", "ontology_release",
                        "software_release", "service_build", "service_contract"}:
        fields.append("version")
    if key in {"depmap", "primekg"}:
        fields.append("doi")
    reuse = REUSE_NOTES.get(key, PUBLIC)
    if key in RIGHTS:
        fields.append("license_url")
        spec["license_url"] = RIGHTS[key][0]
        reuse = RIGHTS[key][1]
    status = "verified_default" if key in VERIFIED.get(spec["operation"], ()) else "implemented_unverified"
    op = dict(status=status, material=spec["kind"], identifiers=IDENTIFIERS[spec["operation"]],
              fields=fields, reuse=reuse, access="free-only", limit="One metadata request, up to 10 cards.",
              checked_at=CHECKED, evidence=EVIDENCE, example=spec["example"], note=spec["note"])
    ENTRIES[key] = {k: spec[k] for k in ("name", "owner", "aliases", "docs_url", "terms_url")}
    ENTRIES[key]["operations"] = {spec["operation"]: op}
ENTRIES["bioregistry"]["operations"]["related_publications"] = {
    **ENTRIES["bioregistry"]["operations"]["directory_record"],
    "status": "verified_default" if "bioregistry" in VERIFIED.get("related_publications", ()) else "implemented_unverified",
    "material": "publication_reference",
    "identifiers": "Bioregistry namespace prefix and publication DOI or PMID",
    "fields": ["id", "title", "url", "source_url", "kind", "doi", "year", "locator", "attribution"],
    "note": "Bibliographic references listed by Bioregistry for a namespace. Cite the publication for scientific claims.",
}
for key, (name, owner, docs, terms, state, note) in LIMITED.items():
    ENTRIES[key] = dict(name=name, owner=owner, docs_url=docs, terms_url=terms, aliases=[],
                        operations={"catalog_metadata": dict(status=state, material="catalog_metadata",
                                    identifiers="publisher", fields=[], reuse="See provider conditions.", access=state,
                                    limit="0 network requests.", checked_at=CHECKED, evidence=terms,
                                    example="current", note=note)})
    BASES[key] = []


for key, spec in catalog_life_optin.CONFIG.items():
    material = {"gtopdb": "publication_reference", "metabolomics_workbench": "study_metadata"}.get(key, "database_release")
    fields = ["id", "title", "url", "source_url", "kind", "attribution", "locator"]
    if material == "database_release":
        fields.append("version")
    op = dict(status="implemented_unverified", delivery="local_display_only", material=material, identifiers=spec["example"],
              fields=fields, reuse=spec["note"], access=f"Opt-in: {spec['gate']}=1. " + spec["note"],
              limit="One publisher metadata request.", checked_at=CHECKED, evidence=EVIDENCE,
              example=spec["example"], note=spec["note"])
    ENTRIES[key] = {k: spec[k] for k in ("name", "owner", "docs_url", "terms_url")}
    ENTRIES[key].update(aliases=[], operations={spec["operation"]: op})
    BASES[key] = [spec["endpoint"]]


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.hrefs.extend(value for key, value in attrs if key == "href" and value)


def _match(pattern, value):
    if isinstance(value, bool) or not isinstance(value, (int, str)) or not re.fullmatch(pattern, str(value), re.ASCII):
        raise ValueError("Invalid publisher metadata")
    return str(value)


def _short(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 220 or not value.isprintable():
        raise ValueError("Invalid publisher label")
    return value.strip()


def _card(spec, identifier, title, locator, **extra):
    row = dict(id=identifier, title=title, kind=spec["kind"], url=spec["endpoint"],
               source_url=spec["endpoint"], locator=locator, attribution=spec["owner"], **extra)
    if "license_url" in spec:
        row["license_url"] = spec["license_url"]
    return row


def _versions(spec, values, locator, *, label=None, pattern=r"[A-Za-z\d._-]{1,45}"):
    values = {_match(pattern, v) for v in values}
    if not values:
        raise ValueError("Missing release metadata")
    ordered = sorted(values, key=lambda v: (tuple(int(p) for p in re.findall(r"\d+", v)), v), reverse=True)
    title = label or spec["name"]
    return [_card(spec, f"{title}:{v}", f"{title} — {v}", locator, version=v) for v in ordered]


def _index(source, spec, data):
    if source in NCBI_DOMAINS:
        _, expected, label = NCBI_DOMAINS[source]
        db, = data["einforesult"]["dbinfo"]
        if db["dbname"] != expected or db["menuname"] != label:
            raise ValueError("Unexpected Entrez index")
        stamp = _match(r"\d{4}/\d\d/\d\d \d\d:\d\d", db["lastupdate"])
        return [_card(spec, "entrez:" + expected, f"NCBI Entrez index {label} — updated {stamp}",
                      "einforesult.dbinfo[0].dbname, menuname, lastupdate")]
    _, expected, label = EBI_DOMAINS[source]
    db, = data["domains"]
    if db["id"] != expected or db["name"] != label:
        raise ValueError("Unexpected EBI Search domain")
    stamp, = [_short(item["value"]) for item in db["indexInfos"] if item["name"] == "Last modification date"]
    _match(r"[A-Za-z]{3} [A-Za-z]{3} \d{2} \d{2}:\d{2}:\d{2} [A-Za-z]{1,6} \d{4}", stamp)
    return [_card(spec, "ebi-search:" + expected, f"EMBL-EBI Search index {label} — updated {stamp}",
                  "domains[0].id, name, indexInfos[Last modification date]")]


def _json_cards(source, spec, data):
    if source in NCBI_DOMAINS or source in EBI_DOMAINS:
        return _index(source, spec, data)
    if source == "reactome":
        return _versions(spec, [data], "database/version", pattern=r"\d+")
    if source == "chembl":
        return _versions(spec, [data["chembl_db_version"]], "chembl_db_version", pattern=r"ChEMBL_\d+")
    if source == "ensembl":
        return _versions(spec, data["releases"], "releases[]", pattern=r"\d+")
    if source == "string":
        first, = data
        return _versions(spec, [first["string_version"]], "[0].string_version", pattern=r"\d+(?:\.\d+)*")
    if source in ("interpro", "pfam"):
        row = data["databases"][source]
        if row["canonical"] != source:
            raise ValueError("Unexpected member database")
        return _versions(spec, [row["version"]], f"databases.{source}.version", label=spec["name"] + " (InterPro index)",
                         pattern=r"\d+(?:\.\d+)*")
    if source == "chebi":
        if data["ontologyId"] != "chebi" or data["config"]["id"] != "chebi":
            raise ValueError("Unexpected OLS ontology")
        return _versions(spec, [data["version"]], "ontologyId, version", label="ChEBI (EMBL-EBI OLS)")
    if source in {"mygene", "myvariant"}:
        if data["biothing_type"] != ("gene" if source == "mygene" else "variant"):
            raise ValueError("Unexpected BioThings service")
        return _versions(spec, [data["build_version"]], "biothing_type, build_version", label=spec["name"] + " data build")
    if source == "gwas_catalog":
        return _versions(spec, [data["data_release_date"]], "data_release_date", pattern=r"\d{4}-\d\d-\d\d")
    if source == "imaging_data_commons":
        return _versions(spec, [data["idc_version"]], "idc_version", pattern=r"v\d+(?:\.\d+)*")
    if source == "cellxgene_census":
        stable = _match(r"\d{4}-\d\d-\d\d", data["stable"])
        if data[stable]["release_build"] != stable:
            raise ValueError("Census alias and build disagree")
        return _versions(spec, [stable], "stable → release_build", label="CELLxGENE Census stable build")
    if source == "gtex":
        versions = [d["datasetId"] for d in data if re.fullmatch(r"gtex_v\d+", d["datasetId"])]
        return _versions(spec, versions, "[].datasetId", label="GTEx analysis dataset")
    if source == "gnomad":
        versions = [m[1] for p in data["prefixes"] if (m := re.fullmatch(r"release/(\d+(?:\.\d+)+)/", p))]
        return _versions(spec, versions, "prefixes[]", label="gnomAD release directory")
    if source == "ols":
        count = data["page"]["totalElements"]
        if type(count) is not int or count < 0:
            raise ValueError("Invalid ontology count")
        return [_card(spec, "ols:ontologies", f"Ontology Lookup Service — {count} ontologies", "page.totalElements")]
    if source == "ucsc":
        if not isinstance(data["publicHubs"], list):
            raise ValueError("Missing hub catalogue")
        return [_card(spec, "ucsc:publicHubs", f"UCSC directory — {len(data['publicHubs'])} public track hubs", "length(publicHubs)")]
    if source in {"sifts", "clinpgx"}:
        if data.get("draft") is not False or data.get("prerelease") is not False:
            raise ValueError("Unpublished release")
        label = "PDBe SIFTS software" if source == "sifts" else "CPIC database (ClinPGx)"
        version = _match(r"v?\d+(?:\.\d+){1,3}", data["tag_name"])
        repo = "PDBeurope/SIFTS" if source == "sifts" else "cpicpgx/cpic-data"
        href = f"https://github.com/{repo}/releases/tag/{version}"
        if data["html_url"] != href:
            raise ValueError("Release from unexpected source")
        rows = _versions(spec, [version], "tag_name, html_url", label=label)
        rows[0]["url"] = href
        return rows
    if source == "ncats_arax":
        title = _short(data["info"]["title"])
        if "ARAX" not in title.upper():
            raise ValueError("Unexpected OpenAPI service")
        return _versions(spec, [data["info"]["version"]], "info.title, info.version", label="ARAX service contract")
    if source == "biosimulators":
        if data["id"] != "copasi" or data["name"] != "COPASI":
            raise ValueError("Unexpected software package")
        return _versions(spec, [data["version"]], "id, name, version", label="COPASI (BioSimulators)")
    if source == "bindingdb":
        if data["id"] != "bb03870458" or data["active_fedora_model_ssi"] != "DamsAssembledCollection":
            raise ValueError("Unexpected library collection")
        title, = data["title_tesim"]
        return [_card(spec, data["id"], _short(title), "id, title_tesim")]
    if source == "primekg":
        row = data["data"]
        if row["datasetPersistentId"] != "doi:10.7910/DVN/IXA7BM" or row["versionState"] != "RELEASED":
            raise ValueError("Unpublished or unrelated dataset")
        major = _match(r"\d+", row["versionNumber"])
        minor = _match(r"\d+", row["versionMinorNumber"])
        result = _card(spec, "doi:10.7910/DVN/IXA7BM", f"PrimeKG — Harvard Dataverse version {major}.{minor}",
                       "data.datasetPersistentId, versionState, versionNumber, versionMinorNumber",
                       doi="10.7910/DVN/IXA7BM", version=f"{major}.{minor}")
        result["url"] = "https://doi.org/10.7910/DVN/IXA7BM"
        return [result]
    if source == "depmap":
        doi = "10.25452/figshare.plus.25880521.v1"
        if data["id"] != 25880521 or data["version"] != 1 or data["doi"] != doi:
            raise ValueError("Unexpected Figshare version")
        result = _card(spec, "doi:" + doi, _short(data["title"]), "id, title, doi, version", doi=doi, version="1")
        result["url"] = "https://doi.org/" + doi
        return [result]
    raise ValueError("Unknown metadata projection")


def _references(data, endpoint, limit):
    publications = data.get("publications", [])
    if not isinstance(publications, list):
        raise ValueError("Invalid namespace publication list")
    cards = {}
    for pos, pub in enumerate(publications):
        if not isinstance(pub, dict) or not pub.get("title"):
            continue
        doi = parse_id(pub.get("doi"))
        pmid = parse_id(pub.get("pubmed"))
        if doi and doi[0] == "doi" and not any(s in {".", ".."} for s in doi[1].split("/")):
            identifier = "doi:" + doi[1]
            href = "https://doi.org/" + quote(doi[1], safe="/")
        elif pmid and pmid[0] == "pmid":
            identifier = "pmid:" + pmid[1]
            href = "https://pubmed.ncbi.nlm.nih.gov/" + pmid[1] + "/"
        else:
            continue
        row = dict(id=identifier, title=_short(pub["title"]), kind="publication_reference", url=href, source_url=endpoint,
                   locator=f"{endpoint}#/publications/{pos}", attribution="Bioregistry (namespace bibliography)")
        if identifier.startswith("doi:"):
            row["doi"] = doi[1]
        year = pub.get("year")
        if type(year) is int and 1000 <= year <= 9999:
            row["year"] = year
        cards.setdefault(identifier, row)
        if len(cards) >= limit:
            break
    return list(cards.values())


def execute(source, operation, value, limit, get):
    if source in catalog_life_optin.CONFIG:
        return catalog_life_optin.execute(source, operation, value, limit, get)
    spec = SPECS.get(source)
    if not spec or operation not in ENTRIES[source]["operations"]:
        raise ValueError("Unsupported metadata operation")
    endpoint = spec["endpoint"]
    if source == "bioregistry":
        prefix = value.lower()
        if prefix not in PREFIXES:
            raise ValueError("Unknown or unsupported namespace")
        endpoint += prefix
    elif value.lower() != spec["example"].lower() and not (not value and spec["example"] == "current"):
        raise ValueError("Expected the documented catalog selector")
    raw = get(endpoint, headers={"Accept": "text/html" if source in ARCHIVES or source in {"brenda", "human_protein_atlas"}
                                         else "text/plain" if source in {"uniprot", "reactome"} else "application/json"})
    if raw is None:
        return []
    try:
        if source in ARCHIVES:
            parser = _Links()
            parser.feed(raw.decode("utf-8"))
            versions = [m[1] for href in parser.hrefs if (m := re.fullmatch(ARCHIVES[source], href, re.ASCII))]
            label = {"ena":"ENA historical sequence release", "rcsb_pdb":"wwPDB weekly status directory",
                     "igsr":"1000 Genomes historical release directory"}.get(source, spec["name"] + " release directory")
            return _versions(spec, versions, "release index: a[href]", label=label)[:limit]
        if source == "uniprot":
            line = raw.decode().splitlines()[0]
            version = re.fullmatch(r"UniProt Knowledgebase Release (\d{4}_\d+) consists of:\s*", line)[1]
            return _versions(spec, [version], "reldate.txt line 1", label="UniProt Knowledgebase")
        if source in {"brenda", "human_protein_atlas"}:
            pattern = (r"\bRelease\s+(20\d\d\.\d+)\s*\(" if source == "brenda" else
                       r">\s*Protein Atlas version (\d+\.\d+)\s*</h2>")
            return _versions(spec, re.findall(pattern, raw.decode("utf-8"), re.I), "publisher release label")[:1 if source == "brenda" else limit]
        data = json.loads(raw)
        if source == "bioregistry":
            if data["prefix"] != prefix or data.get("deprecated", False):
                raise ValueError("Unrelated or deprecated namespace")
            if operation == "related_publications":
                return _references(data, endpoint, limit)
            record = _card(spec, "bioregistry:" + prefix, _short(data["name"]), "prefix, name")
            record["url"] = "https://bioregistry.io/registry/" + prefix
            record["source_url"] = endpoint
            return [record]
        return _json_cards(source, spec, data)[:limit]
    except (AttributeError, KeyError, IndexError, TypeError, ValueError, RecursionError) as exc:
        raise SourceError(source, "invalid_response") from exc
