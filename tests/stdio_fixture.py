"""Run a real CLI or MCP process against the authored JATS sample in test_sources."""

import socket
from unittest.mock import patch

from sprut_search import sources
from sprut_search.cli import main
from test_sources import article


def fixture_metadata(provider, url):
    if provider == "europe_pmc":
        return {"resultList": {"result": [{
            "id": "10", "source": "MED", "doi": "10.1234/orchard", "pmcid": "PMC10",
            "title": "Orchard thermometers and plot identifiers (synthetic fixture)",
            "pubYear": "2024", "authorString": "June Orchard", "isOpenAccess": "Y",
        }]}}
    if provider == "crossref":
        return {"message": {"items": []}}
    return None


if __name__ == "__main__":
    with patch.object(socket, "getaddrinfo", side_effect=AssertionError("Unexpected network")), \
            patch.object(sources, "fetch_json", side_effect=fixture_metadata), \
            patch.object(sources, "fetch", return_value=article()):
        raise SystemExit(main())
