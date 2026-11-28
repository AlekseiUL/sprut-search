"""Public records, registries and manual discovery services."""
from . import catalog_public_archives as archive, catalog_public_records as records
from .source_http import SourceError

BASES = {
    "clinicaltrials": [records.TRIALS], "nasa_ntrs": [records.NASA],
    "inspire_hep": [records.INSPIRE], "wikidata": [records.WIKI],
    "open_library": [records.OPENLIB + "/works", records.OPENLIB + "/search.json"],
    "dblp": [records.DBLP + "/rec", records.DBLP + "/search/publ/api"],
    "common_crawl": [archive.CRAWL], "zenodo_oai": [archive.OAI], "openfda": [archive.FDA],
    "epo_ops": [archive.OPS], "uspto": [archive.USPTO],
}
_FIELDS = ("id", "title", "url", "kind")
_PUBLIC_CHECKS = "docs/checks/public.json"
_VERIFIED = {
    ("clinicaltrials", "search"), ("clinicaltrials", "resolve"), ("clinicaltrials", "results_status"),
    ("nasa_ntrs", "search"), ("nasa_ntrs", "resolve"),
    ("inspire_hep", "search"), ("inspire_hep", "resolve"),
    ("wikidata", "search"), ("wikidata", "resolve"),
    ("open_library", "search"), ("open_library", "resolve"),
    ("common_crawl", "capture"), ("zenodo_oai", "resolve"), ("openfda", "release"),
}


def method(example, identifiers, material, *, fields=(), access="Anonymous, one public GET.",
           reuse="Return record identifiers and bibliographic facts with source attribution.",
           status="implemented_unverified", note="One bounded page of public metadata."):
    return dict(example=example, identifiers=identifiers, material=material, fields=[*_FIELDS, *fields],
                reuse=reuse, access=access, limit="One request and at most 10 cards per lookup.",
                status=status, note=note)


def source(name, owner, docs_url, terms_url, aliases, **operations):
    return dict(name=name, owner=owner, docs_url=docs_url, terms_url=terms_url,
                aliases=aliases, operations=operations)


def search_resolve(ident, query, example, material, **options):
    return dict(search=method(query, "Free-text topic", material, **options),
                resolve=method(example, ident, material, **options))


def manual(name, owner, docs_url, terms_url, aliases, example, note):
    op = method(example, "Public query or bibliographic identifier", "Manual discovery link", fields=(),
                status="manual_only", access="Open the linked service manually.",
                reuse="Observe the service conditions and any rights on individual documents.", note=note)
    op.update(fields=[], limit="No network request from SPRUT.")
    return source(name, owner, docs_url, terms_url, aliases, search=op)


ENTRIES = {
    "clinicaltrials": source("ClinicalTrials.gov", "U.S. National Library of Medicine",
        "https://clinicaltrials.gov/data-api/api", "https://clinicaltrials.gov/about-site/terms-conditions",
        ["ClinicalTrials.gov", "NCT"],
        results_status=method("NCT01206062", "NCT registration ID", "Status of posted aggregate results",
                              fields=("has_results", "value", "unit", "results_first_submitted", "results_first_posted",
                                      "locator", "attribution"),
                              reuse="Cite the registration, the retrieval date and the public results tab.",
                              note="Returns the registry flag, the count of posted outcome-measure entries and available posting dates. The count does not measure treatment effect."),
        **search_resolve("NCT registration ID", "sleep", "NCT00000102", "Study registration metadata",
                         fields=("version", "locator", "attribution"),
                         reuse="Cite ClinicalTrials.gov, the NCT identifier and the retrieval date. Terms apply to sponsor-submitted information.",
                         note="Shows the registered title, source and date of last posted update where available.")),
    "nasa_ntrs": source("NASA Technical Reports Server", "NASA",
        "https://sti.nasa.gov/harvesting-data-from-ntrs/", "https://sti.nasa.gov/disclaimers/", ["NASA NTRS", "NTRS"],
        **search_resolve("NTRS citation number", "lunar", "20050170551", "NASA technical report citation",
                         fields=("year",), reuse="Credit NASA STI. Individual reports can have third-party rights.")),
    "inspire_hep": source("INSPIRE HEP", "INSPIRE collaboration",
        "https://github.com/inspirehep/rest-api-doc", "https://help.inspirehep.net/knowledge-base/terms-of-use/",
        ["INSPIRE-HEP", "INSPIRE literature"],
        **search_resolve("INSPIRE literature recid", "Higgs", "1124337", "High-energy physics bibliography",
                         fields=("doi", "year"), reuse="Return bibliographic facts. Abstracts and linked articles can have separate rights.")),
    "wikidata": source("Wikidata", "Wikimedia community",
        "https://www.wikidata.org/wiki/Wikidata:Data_access", "https://www.wikidata.org/wiki/Wikidata:Licensing",
        ["Wikidata item", "QID"],
        **search_resolve("Wikidata QID", "Higgs", "Q7186", "Entity identity and English label", fields=("license_url",),
                         reuse="Structured Wikidata item data is CC0. Linked pages have their own licenses.")),
    "open_library": source("Open Library", "Internet Archive",
        "https://openlibrary.org/developers/api", "https://openlibrary.org/help/faq/using", ["Open Library works", "OpenLibrary"],
        **search_resolve("Open Library Work ID", "astronomy", "OL45804W", "Book work metadata", fields=("year",),
                         access="Low-volume, user-initiated lookup through the public API.",
                         reuse="Credit the catalog and respect the rights on each book.")),
    "dblp": source("dblp", "Schloss Dagstuhl – Leibniz Center for Informatics",
        "https://dblp.org/faq/How+to+use+the+dblp+search+API.html", "https://dblp.org/db/about/copyright.html", ["DBLP bibliography"],
        **search_resolve("dblp publication key", "relational model", "journals/cacm/Codd70", "Computer science bibliography",
                         fields=("doi", "year", "license_url"), reuse="Bibliographic data is CC0.",
                         note="An automated-access challenge was returned on this network. Observe the host response and use the manual record if needed.")),
    "common_crawl": source("Common Crawl Index", "Common Crawl Foundation",
        "https://index.commoncrawl.org/", "https://commoncrawl.org/terms-of-use", ["Common Crawl", "CDX"],
        capture=method("https://www.nasa.gov/", "Known public HTTP(S) URL", "Capture index metadata",
                       fields=("locator", "year"), reuse="Cite the crawl and timestamp. Captured works retain their own rights.",
                       note="Searches the fixed historical CC-MAIN-2024-10 index for the exact URL. The adapter reads only index rows.")),
    "zenodo_oai": source("OAI-PMH – Zenodo", "CERN / Zenodo",
        "https://developers.zenodo.org/#oai-pmh", "https://about.zenodo.org/policies/", ["OAI-PMH", "Zenodo OAI", "oai:zenodo.org"],
        resolve=method("oai:zenodo.org:7946984", "Zenodo OAI identifier", "Dublin Core repository record",
                       fields=("year", "doi", "license_url", "locator"), reuse="CC0 descriptive metadata. Deposited files retain their own licenses.")),
    "openfda": source("openFDA download releases", "U.S. Food and Drug Administration",
        "https://open.fda.gov/apis/downloads/", "https://open.fda.gov/terms/", ["openFDA", "FDA download manifest"],
        release=method("drug/label", "area/dataset in the public manifest", "Public dataset release metadata",
                       fields=("version", "period", "value", "unit", "locator", "attribution"),
                       reuse="Credit FDA for the manifest date and record count.",
                       note="Reads the release manifest and projects only its dataset name, export date and total record count.")),
    "epo_ops": source("European Patent Office Open Patent Services", "European Patent Office",
        "https://www.epo.org/en/searching-for-patents/data/web-services/ops", "https://www.epo.org/en/service-support/ordering/fair-use",
        ["EPO OPS", "Open Patent Services"],
        resolve=method("EP1000000.A1", "EP publication in EPODOC format with kind code", "Patent publication bibliography",
                       fields=("locator",), access="Requires a local SPRUT_EPO_OPS_ACCESS_TOKEN obtained by the owner.",
                       reuse="OPS conditions and fair use limits apply. Review rights on each publication.",
                       note="Credential-gated implementation. Supply a current OPS access token from a free entitlement to verify a public fixture.")),
    "uspto": source("USPTO Open Data Portal", "U.S. Patent and Trademark Office",
        "https://data.uspto.gov/apis/getting-started", "https://www.uspto.gov/terms-use-uspto-websites",
        ["USPTO", "Patent File Wrapper"],
        resolve=method("16123456", "Eight-digit U.S. patent application number", "Patent application bibliography",
                       fields=("year", "locator"), access="Requires the owner's local SPRUT_USPTO_API_KEY.",
                       reuse="Credit USPTO. Downstream patent materials have separate rights.",
                       note="Credential-gated implementation. An owner-authorized ODP API key is needed to verify a public fixture.")),
    "rsl": manual("Российская государственная библиотека", "Российская государственная библиотека",
        "https://www.rsl.ru/electronic-resources/electronic-catalogue/",
        "https://www.rsl.ru/elektronnye-resursy/elektronnyy-katalog/kak-polzovatsya-elektronnyim-katalogom-rgb/",
        ["РГБ", "Russian State Library"], "Лобачевский", "Use the RSL electronic catalogue. An anonymous automated bibliographic interface has not been verified."),
    "cyberleninka": manual("КиберЛенинка", "КиберЛенинка",
        "https://cyberleninka.ru/", "https://cyberleninka.ru/terms.html", ["КиберЛенинка", "CyberLeninka"],
        "астрономия", "Open the library manually and check the license displayed on the article. Automated discovery terms have not been verified."),
    "espacenet": manual("Espacenet", "European Patent Office",
        "https://www.epo.org/en/searching-for-patents/technical/espacenet", "https://www.epo.org/en/service-support/ordering/fair-use",
        ["Espacenet patent search"], "EP1000000", "Use Espacenet interactively. EPO provides OPS for automation."),
    "wipo_patentscope": manual("PATENTSCOPE", "World Intellectual Property Organization",
        "https://patentscope.wipo.int/", "https://www.wipo.int/en/web/patentscope/data/terms_patentscope",
        ["WIPO PATENTSCOPE", "Patentscope"], "solar cell", "Use PATENTSCOPE interactively under WIPO access terms."),
    "google_patents": manual("Google Patents", "Google",
        "https://patents.google.com/", "https://policies.google.com/terms", ["Google Patents"], "solar cell",
        "Use Google Patents manually. Cloud billing and third-party scraping services are outside this operation."),
    "google_scholar": manual("Google Scholar", "Google",
        "https://scholar.google.com/intl/en-US/scholar/help.html", "https://policies.google.com/terms",
        ["Академия Google", "Google Scholar"], "scientific data stewardship",
        "The official help points automated or bulk users to publishers. Use Scholar interactively."),
}
_HANDLERS = {"clinicaltrials": records.clinicaltrials, "nasa_ntrs": records.nasa, "inspire_hep": records.inspire,
             "wikidata": records.wikidata, "open_library": records.open_library, "dblp": records.dblp,
             "common_crawl": archive.common_crawl, "zenodo_oai": archive.zenodo_oai, "openfda": archive.openfda,
             "epo_ops": archive.epo_ops, "uspto": archive.uspto}

for _source_id, _entry in ENTRIES.items():
    BASES.setdefault(_source_id, [])
    for _name, _op in _entry["operations"].items():
        _op.update(checked_at="2026-11-28", evidence=f"{_PUBLIC_CHECKS}#{_source_id}.{_name}", docs_url=_entry["docs_url"])
        if _source_id == "zenodo_oai":
            _op["evidence"] = f"{_PUBLIC_CHECKS}#zenodo.oai_record"
        if (_source_id, _name) in _VERIFIED:
            _op["status"] = "verified_default"


def execute(source, operation, value, limit, get):
    if source not in ENTRIES or operation not in ENTRIES[source]["operations"]:
        raise ValueError("Unknown public catalog operation")
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 1000 or type(limit) != int or not 1 <= limit <= 10:
        raise ValueError("Expected a bounded public identifier or query and a limit of 1–10")
    handler = _HANDLERS.get(source)
    if handler is None:
        raise SourceError(source, "manual_only")
    return handler(operation, value.strip(), limit, get)
