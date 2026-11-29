"""Catalog for literature and research repositories. Each method has its own receipt."""
from . import catalog_literature_indexes as idx
from . import catalog_literature_repos as repo
from .source_http import SourceError

BASES = {
    "arxiv": [idx.ARXIV],
    "pubmed": [idx.EUTILS + n for n in ("esearch.fcgi", "esummary.fcgi")],
    "pmc": [idx.EUTILS + n for n in ("esearch.fcgi", "esummary.fcgi")] + [idx.OAI],
    "biorxiv": [idx.BXR + "biorxiv/"], "medrxiv": [idx.BXR + "medrxiv/"],
    "openaire": [idx.OPENAIRE], "openalex": [idx.OPENALEX, idx.OPENALEX_BUDGET],
    "doaj": [idx.DOAJ + n for n in ("search/articles/", "articles/")],
    "zenodo": [repo.ZENODO], "hal": [repo.HAL],
    "harvard_dataverse": [repo.DATAVERSE + n for n in ("search", "datasets/:persistentId/versions/")],
    "re3data": [repo.RE3 + "repositories", repo.RE3 + "repository/"],
    "github": [repo.GH + "search/repositories", repo.GH + "repos/"],
    "opencitations": [repo.OC + "citations/", repo.OC + "references/"],
    "software_heritage": [repo.SH + "origin/search/", repo.SH + "resolve/"],
    "unpaywall": [repo.UNPAYWALL], "semantic_scholar": [],
}

FAIR = "10.1038/sdata.2016.18"
PUBMED = "https://www.ncbi.nlm.nih.gov/books/NBK25499/"
NCBI_TERMS = "https://www.ncbi.nlm.nih.gov/home/about/policies/"
PMC_OAI = "https://pmc.ncbi.nlm.nih.gov/tools/oai/"
DEFAULT_FIELDS = ("id", "title", "url", "kind")
BIB = ("doi", "year")
NCBI_FIELDS = (*BIB, "pmid", "pmcid", "integrity", "identity_conflict")
OPENALEX_FIELDS = (*BIB, "relations", "indexed_reference_count", "oa_location")
GRAPH_FIELDS = (*BIB, "version", "license_url", "attribution", "relations", "matched_doi", "member_doi_count")
ZENODO_FIELDS = (*BIB, "version", "version_doi", "concept_doi", "relations")
FILE_FIELDS = ("version", "size_bytes", "checksum", "record_license")
HAL_FIELDS = ("year", "version", "provider_type", "relations")
DATAVERSE_NATIVE = "https://guides.dataverse.org/en/latest/api/native-api.html"
FREE_ACCOUNT = ("Explicit opt-in: owner supplies SPRUT_OPENALEX_KEY and sets SPRUT_OPENALEX_FREE_ACCOUNT=1 "
                "only for an isolated free personal account without payment, auto-top-up or concurrent funding.")

_CHECK_FILE = "docs/checks/literature.json"
# Positive catalog states are assigned per operation only after a live normalized result.
_VERIFIED = {
    "arxiv": {"search", "resolve"}, "pubmed": {"search", "resolve"},
    "pmc": {"search", "resolve", "passage"}, "biorxiv": {"resolve"}, "medrxiv": {"resolve"},
    "openaire": {"search", "resolve"}, "openalex": {"search", "resolve"},
    "doaj": {"search", "resolve"}, "zenodo": {"search", "resolve", "file_manifest"}, "hal": {"search", "resolve"},
    "harvard_dataverse": {"search", "resolve", "file_manifest"}, "re3data": {"search", "resolve"},
    "github": {"search", "resolve", "latest_release"}, "opencitations": {"references", "citations"},
    "software_heritage": {"search", "resolve"},
}


def op(example, identifiers, material="bibliographic record", *, fields=BIB, note="", access="public read",
       reuse="Bibliographic facts with provider attribution. No license grant for linked content.",
       cap="1 page, up to 10 cards", status="implemented_unverified", docs=None):
    return dict(example=example, identifiers=identifiers, material=material, fields=[*DEFAULT_FIELDS, *fields],
                note=note, access=access, reuse=reuse, limit=cap, status=status, docs_url=docs)


def entry(name, owner, docs, terms, aliases, **operations):
    return dict(name=name, owner=owner, docs_url=docs, terms_url=terms, aliases=aliases, operations=operations)


ENTRIES = {
    "arxiv": entry("arXiv", "arXiv", "https://info.arxiv.org/help/api/user-manual.html",
                   "https://info.arxiv.org/help/api/tou.html", ["arXiv.org"],
                   search=op("solar cells", "topic or quoted tool name with optional topic words", "preprint metadata",
                             fields=("year", "version", "relations", "integrity", "text", "locator", "attribution", "license_url"),
                             cap="one connection; at least 3 seconds between API requests",
                             reuse="arXiv API descriptive metadata including author abstracts is CC0 1.0. Article rights vary."),
                   resolve=op("1706.03762", "arXiv ID, optionally versioned", "preprint metadata", fields=("year", "version", "relations", "integrity"), cap="one connection; at least 3 seconds between API requests")),
    "pubmed": entry("PubMed", "US National Library of Medicine", PUBMED, NCBI_TERMS, ["MEDLINE", "PMID"],
                    search=op("FAIR guiding principles", "topic", fields=NCBI_FIELDS, cap="one ESearch + one ESummary, shared E-utilities limit 3 requests/second"),
                    resolve=op("26978244", "PMID", fields=NCBI_FIELDS, cap="one ESummary; shared E-utilities limit 3 requests/second")),
    "pmc": entry("PubMed Central", "US National Library of Medicine", PMC_OAI,
                 "https://pmc.ncbi.nlm.nih.gov/about/copyright/", ["PubMed Central", "PMC", "PMCID"],
                 search=op("FAIR guiding principles", "topic", fields=NCBI_FIELDS, docs=PUBMED, cap="one ESearch + one ESummary, 3 requests/second shared with PubMed"),
                 resolve=op("PMC4792175", "PMCID", fields=NCBI_FIELDS, docs=PUBMED),
                 passage=op("PMC4792175#boxed-text#bx2/p[2]", "PMCID#exact JATS locator", "licensed passage",
                            fields=("text","locator","license_url","attribution","version","table"), cap="one OAI-PMH GetRecord, one exact passage, at most 650 characters",
                            reuse="Verified CC BY or CC0 article text, original authors and license retained.",
                            note="Reads the PMC archive independently through OAI-PMH, checking article identity and article-level rights.")),
    "biorxiv": entry("bioRxiv", "bioRxiv", "https://api.biorxiv.org/", "https://www.biorxiv.org/about-biorxiv",
                     ["bioRxiv preprints"], resolve=op("10.1101/2021.01.21.427563","preprint DOI","preprint version metadata", fields=(*BIB,"version","relations"),
                                      note="Publisher details API accepts a DOI or date range. Topic discovery uses publication indexes.")),
    "medrxiv": entry("medRxiv", "medRxiv", "https://api.biorxiv.org/", "https://www.medrxiv.org/content/about-medrxiv",
                     ["medRxiv preprints"], resolve=op("10.1101/2025.01.31.25321503","preprint DOI","preprint version metadata", fields=(*BIB,"version","relations"),
                                      note="Publisher details API accepts a DOI or date range. Topic discovery uses publication indexes.")),
    "openaire": entry("OpenAIRE Graph","OpenAIRE","https://graph.openaire.eu/docs/apis/graph-api/filter-based-queries/research-products/",
                      "https://graph.openaire.eu/docs/license/",["OpenAIRE Graph"],
                      search=op("astropy","topic",fields=GRAPH_FIELDS,reuse="OpenAIRE Graph CC BY. Component files have separate terms."),
                      resolve=op(FAIR,"DOI",fields=GRAPH_FIELDS,reuse="OpenAIRE Graph CC BY. Merged Graph objects can carry more than one PID.")),
    "openalex": entry("OpenAlex","OurResearch","https://help.openalex.org/data/works/",
                      "https://help.openalex.org/access/pricing/",["OpenAlex Works"],
                      search=op("solar cells","topic",access="anonymous free request only; current budget may return 429"),
                      search_free_key=op("solar cells", "topic", access=FREE_ACCOUNT,
                                         docs="https://help.openalex.org/api/authentication/",
                                         cap="one free rate-limit preflight and one bounded search if allowance remains",
                                         note="No confirmed personal key in the live audit. The account must stay free and unfunded during use. "
                                              "Balance checks cannot prevent concurrent account changes. Default searches are anonymous."),
                      resolve=op("W2302501749","OpenAlex Work ID or DOI",fields=OPENALEX_FIELDS,access="anonymous free request only; no purchased credits")),
    "doaj": entry("Directory of Open Access Journals","DOAJ","https://doaj.org/api/v4/docs",
                  "https://doaj.org/terms/",["DOAJ Articles"],
                  search=op("astronomy","topic"),
                  resolve=op("000127060bca4c0a875d4412b5657a04","DOAJ article ID")),
    "zenodo": entry("Zenodo","CERN / Zenodo","https://developers.zenodo.org/","https://about.zenodo.org/policies/",
                    ["Zenodo Records"],search=op("astropy","topic","research output metadata",fields=ZENODO_FIELDS),
                    resolve=op("7946984","Zenodo record number","research output metadata",fields=ZENODO_FIELDS),
                    file_manifest=op("7946984", "exact Zenodo record number", "deposited file metadata",
                                     fields=(*FILE_FIELDS, "version_doi", "concept_doi", "file_access"),
                                     note="Lists file identifiers, names and reported checksums in this release. No file downloads.")),
    "hal": entry("HAL","CCSD","https://api.archives-ouvertes.fr/docs/search/","https://about.hal.science/en/principles/",
                 ["HAL Open Science"],search=op("astronomy","topic",fields=HAL_FIELDS),
                 resolve=op("insu-01500368v1","HAL record ID, optionally pinned to vN",fields=HAL_FIELDS)),
    "harvard_dataverse": entry("Harvard Dataverse","Harvard Dataverse","https://guides.dataverse.org/en/latest/api/search.html",
                               "https://dataverse.harvard.edu/terms.html",["Dataverse","Harvard Dataverse"],
                               search=op("solar","topic","published dataset metadata",fields=(*BIB,"version")),
                               resolve=op("10.7910/DVN/TXTQAL","dataset DOI, optional #major.minor","published version metadata",
                                          docs=DATAVERSE_NATIVE,fields=(*BIB,"version")),
                               file_manifest=op("10.7910/DVN/TXTQAL#1.0","dataset DOI, optional #major.minor",
                                                "file metadata for a published dataset version", docs=DATAVERSE_NATIVE,
                                                fields=(*FILE_FIELDS, "dataset_doi", "restricted"),
                                                note="Reports restriction flags and provider checksums. No file downloads.")),
    "re3data": entry("re3data","re3data","https://www.re3data.org/api/doc/","https://www.re3data.org/about",
                     ["Registry of Research Data Repositories"], search=op("Zenodo","topic","repository registry entry",fields=("doi","attribution")),
                     resolve=op("r3d100000001","re3data ID","repository registry entry",fields=("doi","attribution"))),
    "github": entry("GitHub","GitHub","https://docs.github.com/en/rest/repos/repos",
                    "https://docs.github.com/en/site-policy/github-terms/github-terms-of-service",["GitHub repositories","GitHub Releases"],
                    search=op("astropy in:name","topic","public software repository identity",fields=("year","license_spdx"),
                              docs="https://docs.github.com/en/rest/search/search#search-repositories"),
                    resolve=op("astropy/astropy","owner/repository","public software repository identity",fields=("year","license_spdx")),
                    latest_release=op("astropy/astropy","owner/repository","published release metadata",fields=("year","version"),
                                      docs="https://docs.github.com/en/rest/releases/releases#get-the-latest-release")),
    "opencitations": entry("OpenCitations Index","OpenCitations","https://api.opencitations.net/index/v2",
                           "https://opencitations.net/",["OpenCitations Index","OCI"],
                           references=op(FAIR,"citing DOI","outgoing bibliographic relation",fields=("attribution","citing","cited"),cap="one bounded response, up to 10 edges; service may return a longer list"),
                           citations=op("10.1016/j.solener.2020.02.052","cited DOI","incoming bibliographic relation",fields=("attribution","citing","cited"),cap="one bounded response, up to 10 edges; service may return a longer list")),
    "software_heritage": entry("Software Heritage","Software Heritage","https://archive.softwareheritage.org/api/1/",
                               "https://www.softwareheritage.org/legal/api-terms-of-use/",["Software Heritage Archive","SWHID"],
                               search=op("astropy","origin URL substring","archived origin identity",fields=("year",)),
                               resolve=op("swh:1:dir:4b825dc642cb6eb9a060e54bf8d69288fbee4904","core SWHID","archived object identity",fields=())),
    "unpaywall": entry("Unpaywall","OurResearch","https://unpaywall.org/products/api","https://unpaywall.org/faq",[],
                       resolve=op(FAIR,"DOI","open-access landing and access status",fields=(*BIB,"locator","attribution","version","oa_location"),
                                  access="local owner-provided SPRUT_UNPAYWALL_EMAIL required",
                                  note="The provider requires a real contact address. Supply an address explicitly and repeat the DOI fixture.")),
    "semantic_scholar": entry("Semantic Scholar","Allen Institute for AI","https://api.semanticscholar.org/api-docs/graph",
                              "https://api.semanticscholar.org/license/",["S2","Semantic Scholar Academic Graph"],
                              search=op("solar cells","topic",fields=(),status="blocked",access="permission required",
                                        reuse="Check the API license and written permission for this distribution and transfer to hosts.",
                                        note="The default general-purpose use exceeds the standard API grant. Obtain a suitable license from AI2 before enabling the method.")),
}


def _finalize():
    for source, record in ENTRIES.items():
        for operation, method in record["operations"].items():
            if operation in _VERIFIED.get(source, ()):
                method["status"] = "verified_default"
            method["docs_url"] = method.get("docs_url") or record["docs_url"]
            method.update(evidence=f"{_CHECK_FILE}#{source}.{operation}", checked_at="2026-11-28")


_finalize()


def execute(source, operation, value, limit, get):
    if source not in ENTRIES or operation not in ENTRIES[source]["operations"]:
        raise ValueError("Unknown literature operation")
    if not isinstance(value,str) or not value.strip() or len(value) > 800 or type(limit) != int or not 1 <= limit <= 10:
        raise ValueError("Provide a public identifier or query and a limit of 1–10")
    if source == "semantic_scholar":
        raise SourceError(source, "source_policy")
    if source == "arxiv":
        return idx.arxiv(operation, value, limit, get)
    if source in ("pubmed", "pmc"):
        return idx.ncbi(source, operation, value, limit, get)
    if source in ("biorxiv", "medrxiv"):
        return idx.biorxiv(source, value, limit, get)
    if source == "unpaywall":
        return repo.unpaywall(value, get)
    handler = {"openaire": idx.openaire, "openalex": idx.openalex, "doaj": idx.doaj,
               "zenodo": repo.zenodo, "hal": repo.hal, "harvard_dataverse": repo.dataverse,
               "re3data": repo.re3data, "github": repo.github, "opencitations": repo.opencitations,
               "software_heritage": repo.heritage}[source]
    return handler(operation, value, limit, get)
