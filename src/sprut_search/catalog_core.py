"""The four original adapters, exposed through the same operation catalog."""
import re

from . import sources
from .catalog_literature_common import doi, located_passage
from .records import parse_id
from .registry import REGISTRY

BASES = {source: [config["base_url"]] for source, config in REGISTRY.items()}
_NAMES = {"crossref":"Crossref", "datacite":"DataCite", "eric":"ERIC", "europe_pmc":"Europe PMC"}
_OWNERS = {"crossref":"Crossref", "datacite":"DataCite", "eric":"Institute of Education Sciences",
           "europe_pmc":"Europe PMC / EMBL-EBI"}
_ALIASES = {"crossref":["Crossref REST"], "datacite":["DataCite Public API"],
            "eric":["Education Resources Information Center"], "europe_pmc":["Europe PMC","EuropePMC"]}
_EXAMPLES = {"crossref":{"search":"solar cell stability","resolve_doi":"10.1038/sdata.2016.18"},
             "datacite":{"search":"astronomy","resolve_doi":"10.7910/DVN/TXTQAL"},
             "eric":{"search":"peer tutoring","resolve_eric":"ED288854"},
             "europe_pmc":{"search":"FAIR guiding principles","resolve_doi":"10.1038/sdata.2016.18",
                           "resolve_pmid":"26978244","resolve_pmcid":"PMC4792175",
                           "read_licensed_passage":"PMC4792175#boxed-text#bx2/p[2]"}}
_IDENTIFIERS = {"search":"topic", "resolve_doi":"DOI", "resolve_eric":"ERIC accession",
                "resolve_pmid":"PMID","resolve_pmcid":"PMCID","read_licensed_passage":"PMCID#exact JATS locator"}
_METADATA = ("authors","year","doi","pmid","pmcid","eric","version","integrity","relations","open_access")
_SOURCE_FIELDS = {"crossref":("authors","year","doi","integrity","relations"),
                  "datacite":("authors","year","doi","version","relations","integrity"),
                  "eric":("authors","year","eric","doi","integrity"),
                  "europe_pmc":("authors","year","doi","pmid","pmcid","integrity","open_access")}
_VERIFIED = {
    "eric": {"search", "resolve_eric"},
    "crossref": {"search", "resolve_doi"},
    "datacite": {"search", "resolve_doi"},
    "europe_pmc": {"search", "resolve_doi", "resolve_pmid", "resolve_pmcid", "read_licensed_passage"},
}


def _entry(source, definition):
    operations = {}
    for method in definition["capabilities"]:
        reading = method == "read_licensed_passage"
        extra = ("text","locator","attribution","license_url","table") if reading else _SOURCE_FIELDS[source]
        operations[method] = dict(
            status="verified_default" if method in _VERIFIED.get(source, ()) else "implemented_unverified",
            material="licensed article passage" if reading else "bibliographic record",
            identifiers=_IDENTIFIERS[method], fields=["id","title","url","kind", *extra],
            reuse=("Verified CC BY or CC0 passage with original attribution and license."
                   if reading else definition["permitted_fields"]),
            access="public read", limit="one requested passage, max 650 characters" if reading else "one request, maximum 10 returned cards",
            checked_at="2026-11-28", evidence=f"docs/checks/core.json#{source}.{method}",
            example=_EXAMPLES[source][method], docs_url=definition["docs_url"], terms_url=definition["terms_url"],
            note="Publication IDs can overlap across bibliographic indexes.",
        )
    return dict(definition, name=_NAMES[source], owner=_OWNERS[source], aliases=_ALIASES[source], operations=operations)


ENTRIES = {source:_entry(source, cfg) for source, cfg in REGISTRY.items()}


def execute(source, operation, value, limit, get):
    """Reuse the native adapters, including their network budget and identity/rights checks."""
    if source not in ENTRIES or operation not in ENTRIES[source]["operations"]:
        raise ValueError("Unknown bibliographic operation")
    if not isinstance(value, str) or not value.strip() or type(limit) != int or not 1 <= limit <= 10:
        raise ValueError("Provide a public identifier or topic and a limit of 1–10")
    if operation == "read_licensed_passage":
        ident, sep, locator = value.partition("#")
        parsed = parse_id(ident)
        if not parsed or parsed[0] != "pmcid" or not sep or not re.fullmatch(r"[\w:#./\[\]-]{1,210}", locator):
            raise ValueError("Expected PMCID#exact-JATS-locator")
        paragraphs = sources.read_passages(parsed[1])
        return located_passage(source, parsed[1], locator, paragraphs, "https://europepmc.org/articles/" + parsed[1])
    target = None
    if operation == "search":
        rows = sources.search_core(source, value, limit)
    else:
        field = operation.removeprefix("resolve_")
        target = parse_id(value)
        if not target or target[0] != field:
            raise ValueError("Identifier does not match this operation")
        if field == "doi":
            doi(value)  # Also reject dot-segment paths in identifiers.
        rows = sources.resolve(source, target[1])
    result = []
    for row in rows[:limit]:
        if target and parse_id(row.get(target[0])) != target:
            continue
        identifier = (target[1] if target else None) or next(
            (row.get(k) for k in ("eric","doi","pmcid","pmid","source_url") if row.get(k)), None)
        if not identifier or not row.get("title") or not row.get("url"):
            continue
        result.append(dict(id=identifier, title=row["title"], url=row["url"], kind=row.get("kind") or "publication",
                           **{k: row[k] for k in _METADATA if row.get(k) not in (None,"",[])}))
    return result
