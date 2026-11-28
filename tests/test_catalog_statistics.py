"""Authored fixed records for the public statistical operations."""
import json
import os
import unittest
from unittest.mock import patch

from sprut_search import catalog, catalog_statistics as statistics
from sprut_search.engine import Engine
from sprut_search.source_http import SourceError


class StatisticalRecords(unittest.TestCase):
    def setUp(self):
        self.credentials = patch.dict(os.environ, {key: "test-credential-only" for key in
             ["SPRUT_NOAA_CDO_KEY", "SPRUT_FRED_KEY", "SPRUT_DATA_COMMONS_KEY"]})
        self.credentials.start()
        self.addCleanup(self.credentials.stop)

    def test_projections_and_failure_states(self):
        event = dict(id="test123", properties=dict(title="Example event", url="https://example.org/event",
                     time=1609459200000, mag=7.2, magType="mw"), geometry={"coordinates": [8, 9]})
        examples = [
            ("usgs", "resolve", "test123", event, "test123"),
            ("usgs", "search", "2021-01-01/6", {"features": [event]}, "test123"),
            ("world_bank", "observation", "JPN/SP.POP.TOTL/2020",
             [{}, [dict(indicator=dict(id="SP.POP.TOTL", value="Population"), countryiso3code="JPN",
                     country=dict(value="Japan"), date="2020", value=0)]], "JPN/SP.POP.TOTL/2020"),
            ("us_treasury", "observation", "2020-12-31", {"data": [dict(record_date="2020-12-31",
                     country_currency_desc="Example-Currency", exchange_rate="2.70")]}, "2020-12-31/Example-Currency"),
            ("openml", "resolve", "23", {"data_set_description": dict(id="23", name="Fixture", version=2)}, "23"),
            ("openml", "search_name", "Fixture", {"data": {"dataset":[dict(did=23, name="Fixture", version=2)]}}, "23"),
            ("gbif", "match", "Plant species", dict(matchType="EXACT", usageKey=22, scientificName="Plant species"), "22"),
            ("noaa_cdo", "resolve", "GHCND", dict(id="GHCND", name="Example", mindate="2000", maxdate="2010"), "GHCND"),
            ("fred", "resolve", "UNRATE", {"seriess": [dict(id="UNRATE", title="Example", units="Percent")]}, "UNRATE"),
            ("data_commons", "observation", "country/JPN Count_Person 2020", {
                "byVariable":{"Count_Person":{"byEntity":{"country/JPN":{"orderedFacets":[
                    {"facetId":"f1","observations":[{"date":"2020","value":0}]}]}}}},
                "facets":{"f1":{"provenanceUrl":"https://example.org/table","importName":"Fixture"}}},
                "country/JPN/Count_Person/2020/f1"),
        ]
        for source, method, value, payload, expected in examples:
            with self.subTest(source=source, method=method):
                if isinstance(payload, dict):
                    payload["private_field"] = "NEVER_FORWARD_MARKER"
                with patch("sprut_search.source_http.fetch", return_value=json.dumps(payload).encode()):
                    report = catalog.lookup(source, method, value)
                self.assertEqual(report["status"], "ok", report)
                self.assertEqual(report["records"][0]["id"], expected)
                self.assertNotIn("NEVER_FORWARD", str(report))
                self.assertNotIn("test-credential-only", str(report))
                self.assertNotIn("coordinates", str(report))
                for response, state in [(None, "empty"), (b"not JSON", "source_error")]:
                    with patch("sprut_search.source_http.fetch", return_value=response):
                        self.assertEqual(catalog.lookup(source, method, value)["status"], state)
                with patch("sprut_search.source_http.fetch", side_effect=SourceError(source, "rate_limited")):
                    report = catalog.lookup(source, method, value)
                    self.assertEqual(report["coverage"][0]["reason"], "rate_limited")

    def test_offline_and_missing_credentials_do_not_open_network(self):
        with patch.dict(os.environ, {}, clear=True), patch("sprut_search.source_http.fetch") as http:
            for source, entry in statistics.ENTRIES.items():
                for name, op in entry["operations"].items():
                    r = Engine("offline").catalog(source, name, op["example"], profile="free-only")
                    self.assertFalse(r["coverage"][0]["called"])
                    if op["access"].startswith("SPRUT_"):
                        r = catalog.lookup(source, name, op["example"])
                        self.assertEqual(r["coverage"][0]["reason"], "credential_required")
            http.assert_not_called()

    def test_mismatched_identity_and_unknown_values(self):
        with patch("sprut_search.source_http.fetch", return_value=b'{"data_set_description":{"id":"99"}}'):
            self.assertEqual(catalog.lookup("openml", "resolve", "21")["status"], "empty")
        data = [{}, [{"indicator":{"id":"SP.POP.TOTL"}, "countryiso3code":"GEO", "date":"2020", "value":None}]]
        with patch("sprut_search.source_http.fetch", return_value=json.dumps(data).encode()):
            self.assertEqual(catalog.lookup("world_bank", "observation", "GEO/SP.POP.TOTL/2020")["records"], [])
