"""Shortlists for source discovery. Reading a shortlist never contacts a provider."""
from typing import NamedTuple


class SearchTask(NamedTuple):
    workflow: str
    operations: tuple[str, ...]


TASKS = {
    "papers": SearchTask(
        "Use search for a reading list. Start with a distinctive title, subject or author. "
        "Check the DOI of a promising hit before broadening to another index.",
        ("crossref.search", "crossref.resolve_doi", "openalex.search", "doaj.search", "hal.search")),
    "evidence": SearchTask(
        "Use research with the original public question and its constraints. Check the paper, measured outcome and "
        "study population. Use an exact passage operation only with a known PMCID and paragraph locator. "
        "A finding needs a supporting passage, attribution and a primary link.",
        ("crossref.resolve_doi", "europe_pmc.resolve_doi", "europe_pmc.read_licensed_passage", "pmc.passage")),
    "biomedical_papers": SearchTask(
        "Search for published studies with the population, exposure and outcome. Follow a PMID to the exact article, "
        "then check a permitted passage for the finding. Count repeated index records as one work.",
        ("pubmed.search", "pubmed.resolve", "europe_pmc.search", "pmc.resolve", "pmc.passage")),
    "education": SearchTask(
        "Start with the learner population, teaching method and outcome in ERIC. Resolve the ED/EJ number. "
        "Use a DOI, when supplied, to check a published version.",
        ("eric.search", "eric.resolve_eric", "crossref.resolve_doi")),
    "preprints": SearchTask(
        "For an arXiv subject, start with short topic terms. Keep the archive ID and version. "
        "For a known bioRxiv or medRxiv preprint use its DOI. Verify a related journal version separately.",
        ("arxiv.search", "arxiv.resolve", "biorxiv.resolve", "medrxiv.resolve")),
    "citations": SearchTask(
        "Begin with the DOI of one work. Choose references for the works it cites, or citations for works citing it. "
        "Check the citing paper before attributing a finding to it.",
        ("opencitations.references", "opencitations.citations", "crossref.resolve_doi")),
    "open_copy": SearchTask(
        "Use a known DOI to find a public copy or a PMCID. Confirm the identity and licence of the version you read.",
        ("europe_pmc.resolve_doi", "pmc.resolve", "unpaywall.resolve")),
    "datasets": SearchTask(
        "Search for the measured object, setting and dataset name. Resolve the selected record and its version. "
        "If file names matter, request the repository's version-specific manifest.",
        ("datacite.search", "zenodo.search", "harvard_dataverse.search", "openml.search_name",
         "zenodo.file_manifest", "harvard_dataverse.file_manifest")),
    "repositories": SearchTask(
        "Find a repository by name or discipline, then search the chosen repository for the actual dataset.",
        ("re3data.search", "re3data.resolve", "openaire.search")),
    "software": SearchTask(
        "Use the project name and owner to identify the public repository. For a published version check the release. "
        "Use a DOI for an archived deposit or a SWHID for a specific preserved object.",
        ("github.search", "github.resolve", "github.latest_release", "datacite.resolve_doi", "software_heritage.resolve")),
    "trials": SearchTask(
        "Identify the registered trial by short topic or NCT number. Check results_status for posted outcomes. "
        "For an effect estimate, follow the publication and verify its results section.",
        ("clinicaltrials.search", "clinicaltrials.resolve", "clinicaltrials.results_status", "pubmed.search")),
    "statistics": SearchTask(
        "Choose the indicator, geography, unit and period. World Bank returns a country-year observation. "
        "Treasury returns reporting exchange rates, Data Commons a sourced observation and FRED a series definition. "
        "Keep the provider, units and date with each number.",
        ("world_bank.observation", "us_treasury.observation", "data_commons.observation", "fred.resolve")),
    "earthquakes": SearchTask(
        "Start with a UTC date and minimum magnitude, or resolve the known event ID. "
        "Use the event's published UTC origin time and magnitude scale.",
        ("usgs.search", "usgs.resolve")),
    "weather_catalog": SearchTask(
        "Use a known NOAA dataset ID to check its coverage dates. Actual station observations require another operation.",
        ("noaa_cdo.resolve",)),
    "aerospace": SearchTask(
        "Search NASA technical reports for the mission, instrument or report topic, then resolve the document ID.",
        ("nasa_ntrs.search", "nasa_ntrs.resolve")),
    "particle_physics": SearchTask(
        "Search INSPIRE for an experiment, collaboration or distinctive title. Check the selected record, "
        "then follow its DOI or preprint for the original observation.",
        ("inspire_hep.search", "inspire_hep.resolve", "arxiv.search", "crossref.resolve_doi")),
    "taxonomy": SearchTask(
        "Submit the scientific taxon name to check its identity. Use the returned GBIF taxon identifier and name.",
        ("gbif.match",)),
    "patents": SearchTask(
        "Identify the jurisdiction, publication or application number and kind code. Use the matching patent office "
        "when authorized. For a manual operation return the browser link and identify who must open it.",
        ("epo_ops.resolve", "uspto.resolve", "espacenet.search", "wipo_patentscope.search", "google_patents.search")),
    "books": SearchTask(
        "Use title words and the author's name to find a work. Preserve the returned work or catalog identifier.",
        ("open_library.search", "open_library.resolve", "rsl.search")),
    "entities": SearchTask(
        "Look up an entity by name, disambiguate the candidates and resolve its QID. Scientific findings require "
        "the supporting publication or dataset.",
        ("wikidata.search", "wikidata.resolve")),
    "web_archives": SearchTask(
        "Use the exact public URL to check capture metadata in the indexed crawl. Read the timestamp with its crawl ID.",
        ("common_crawl.capture",)),
    "database_versions": SearchTask(
        "For a named specialist database, look it up with sources_status(source=...) to see its precise scope and input. "
        "Examples below distinguish database releases, service builds, index updates and associated bibliography. "
        "Report the actual type supplied by the publisher.",
        ("reactome.release", "mygene.build_metadata", "geo.index_metadata", "bioregistry.related_publications")),
}
