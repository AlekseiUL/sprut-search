"""Source policies for the operations implemented by this release."""
REGISTRY = {
    "eric": {
        "base_url": "https://api.ies.ed.gov/eric/",
        "docs_url": "https://eric.ed.gov/pdf/Using_ERIC_API_for_Research_Topics.pdf",
        "terms_url": "https://ies.ed.gov/learn/blog/changes-eric-selection-policy",
        "capabilities": ["search", "resolve_eric"],
        "permitted_fields": "bibliographic facts and source link; full text and abstracts excluded",
    },
    "crossref": {
        "base_url": "https://api.crossref.org/works",
        "docs_url": "https://www.crossref.org/documentation/retrieve-metadata/rest-api/",
        "terms_url": "https://www.crossref.org/services/metadata-retrieval/",
        "capabilities": ["search", "resolve_doi"],
        "permitted_fields": "bibliographic facts and relations; abstracts excluded",
    },
    "datacite": {
        "base_url": "https://api.datacite.org/dois",
        "docs_url": "https://support.datacite.org/docs/api",
        "terms_url": "https://support.datacite.org/docs/harvesting-datacite-doi-metadata",
        "capabilities": ["search", "resolve_doi"],
        "permitted_fields": "bibliographic facts, resource type, version, relations (CC0 metadata)",
    },
    "europe_pmc": {
        "base_url": "https://www.ebi.ac.uk/europepmc/webservices/rest/",
        "docs_url": "https://europepmc.org/RestfulWebService",
        "terms_url": "https://europepmc.org/Copyright",
        "capabilities": ["search", "resolve_doi", "resolve_pmid", "resolve_pmcid", "read_licensed_passage"],
        "permitted_fields": "bibliographic facts; short licensed article-body passages with attribution",
    },
}
