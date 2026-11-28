"""Offline regression fixtures for public records, record identity and access gates."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from sprut_search import catalog, catalog_public as public


class PublicCatalogTests(unittest.TestCase):
    def run_fixture(self, source, op, value, payload, **extras):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        with patch("sprut_search.source_http.fetch", return_value=raw) as fetch:
            result = catalog.lookup(source, op, value, limit=1, **extras)
        self.assertEqual(result["status"], "ok", (source, op, result["gaps"]))
        self.assertTrue(result["coverage"][0]["called"])
        self.assertEqual(len(result["records"]), 1)
        row = result["records"][0]
        self.assertEqual(row["read_scope"], "metadata")
        self.assertNotIn("DO_NOT_FORWARD", str(result))
        return row, fetch.call_args

    def test_badges_match_individual_cli_receipts(self):
        receipt_path = Path(__file__).resolve().parents[1] / "docs/checks/public.json"
        checks = json.loads(receipt_path.read_text(encoding="utf-8"))["operations"]
        directory = catalog.entries()
        expected = set()
        for adapter, item in public.ENTRIES.items():
            for op in item["operations"]:
                source, method = ("zenodo", "oai_record") if adapter == "zenodo_oai" else (adapter, op)
                key = source + "." + method
                expected.add(key)
                entry = directory[source]["operations"][method]
                check = checks[key]
                self.assertTrue(entry["evidence"].endswith("#" + key))
                self.assertEqual(entry["status"] == "verified_default", check["status"] == "ok")
                self.assertEqual(check["called"], check["http_requests"] > 0)
                if check["status"] == "ok":
                    self.assertGreater(check["returned"], 0)
        self.assertEqual(expected, set(checks))

    def test_search_and_identifier_records(self):
        trial = {"protocolSection": {"identificationModule": {"nctId": "NCT00000102", "briefTitle": "Fixture"},
                                     "statusModule": {"lastUpdatePostDateStruct": {"date": "2025-02-05"}}},
                 "resultsSection": "DO_NOT_FORWARD"}
        nasa = {"id": 20050170551, "title": "Fixture lunar report", "abstract": "DO_NOT_FORWARD",
                "publications": [{"publicationDate": "2005-01-01"}]}
        inspire = {"metadata": {"control_number": 1124337, "titles": [{"title": "Fixture paper"}],
                                "dois": [{"value": "10.1234/example"}], "cut": "DO_NOT_FORWARD"}}
        ol = {"key": "/works/OL45804W", "title": "Fixture catalog book", "description": "DO_NOT_FORWARD"}
        wiki = {"id": "Q7186", "label": "Example", "description": "DO_NOT_FORWARD"}
        cases = [
            ("clinicaltrials", "NCT00000102", trial, {"studies": [trial]}, "NCT00000102"),
            ("nasa_ntrs", "20050170551", nasa, {"results": [nasa]}, "20050170551"),
            ("inspire_hep", "1124337", {"hits": {"hits": [inspire]}}, {"hits": {"hits": [inspire]}}, "1124337"),
            ("wikidata", "Q7186", {"entities": {"Q7186": {"id": "Q7186", "labels": {"en": {"value": "Example"}}}}},
             {"search": [wiki]}, "Q7186"),
            ("open_library", "OL45804W", ol, {"docs": [ol]}, "OL45804W"),
            ("dblp", "journals/x/One",
             b'<dblp><article key="journals/x/One"><title>A <i>work</i>.</title><ee>https://doi.org/10.1234/test</ee></article></dblp>',
             {"result": {"hits": {"hit": [{"info": {"key": "journals/x/One", "title": "A work.", "year": "2022"}}]}}},
             "journals/x/One"),
        ]
        for source, ident, resolved, searched, expected in cases:
            for method, value, fixture in (("resolve", ident, resolved), ("search", "glass & water", searched)):
                with self.subTest(source=source, method=method):
                    row, call = self.run_fixture(source, method, value, fixture)
                    self.assertEqual(row["id"], expected)
                    self.assertTrue(row["url"].startswith("https://"))
                    parsed = urlsplit(call.args[1])
                    self.assertIn(parsed.hostname, {urlsplit(p).hostname for p in public.BASES[source]})
                    if method == "search":
                        self.assertIn(value, [x for vals in parse_qs(parsed.query).values() for x in vals])
                    if method == "resolve" and source == "dblp":
                        self.assertEqual(row["title"], "A work.")

    def test_study_results_status_is_an_aggregate_registry_count(self):
        ident = "NCT01206062"
        protocol = {"identificationModule": {"nctId": ident, "briefTitle": "Example trial"}}
        result = {"protocolSection": {**protocol, "statusModule": {
            "resultsFirstPostDateStruct": {"date": "2020-01-02"}, "resultsFirstSubmitDate": "2019-11-01"}},
            "hasResults": True, "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": [
                {"title": "Fixture", "groups": [{"value": "DO_NOT_FORWARD"}]},
                {"title": "DO_NOT_FORWARD"}]}}}
        row, call = self.run_fixture("clinicaltrials", "results_status", ident, result)
        self.assertEqual((row["has_results"], row["value"], row["unit"]), (True, 2, "posted outcome measures"))
        self.assertEqual(row["results_first_posted"], "2020-01-02")
        self.assertEqual(row["results_first_submitted"], "2019-11-01")
        self.assertEqual(row["url"], "https://clinicaltrials.gov/study/NCT01206062?tab=results")
        requested = parse_qs(urlsplit(call.args[1]).query)["fields"][0].split(",")
        self.assertEqual(set(requested), {"NCTId", "BriefTitle", "HasResults", "ResultsFirstPostDate",
                                        "ResultsFirstSubmitDate", "OutcomeMeasureTitle"})
        no_results = {"protocolSection": protocol, "hasResults": False}
        row, _ = self.run_fixture("clinicaltrials", "results_status", ident, no_results)
        self.assertIs(row["has_results"], False)
        self.assertEqual(row["value"], 0)
        self.assertNotIn("results_first_posted", row)
        for obj in [{**result, "hasResults": False}, {"protocolSection": protocol},
                    {**no_results, "hasResults": "false"}]:
            with patch("sprut_search.source_http.fetch", return_value=json.dumps(obj).encode()):
                self.assertEqual(catalog.lookup("clinicaltrials", "results_status", ident)["status"], "source_error")
        with patch("sprut_search.source_http.fetch", return_value=None):
            self.assertEqual(catalog.lookup("clinicaltrials", "results_status", ident)["status"], "empty")

    def test_missing_and_mismatched_records(self):
        cases = [
            ("wikidata", "Q7186", {"entities": {"Q7186": {"id": "Q7186", "missing": ""}}}, "empty"),
            ("wikidata", "Q7186", {"error": {"code": "rateLimit"}}, "source_error"),
            ("open_library", "OL45804W", {"title": "Other", "key": "/works/OL1W"}, "source_error"),
            ("inspire_hep", "1124337", {"hits": {"hits": []}}, "empty"),
            ("nasa_ntrs", "20050170551", {"id": 20050170550, "title": "Wrong"}, "source_error"),
            ("clinicaltrials", "NCT00000102", {"protocolSection": {"identificationModule": {
                "nctId": "NCT00000103", "briefTitle": "Wrong"}}}, "source_error"),
        ]
        for source, value, payload, status in cases:
            with self.subTest(source=source, status=status), patch("sprut_search.source_http.fetch", return_value=json.dumps(payload).encode()):
                result = catalog.lookup(source, "resolve", value)
                self.assertEqual(result["status"], status)
                self.assertEqual(result["records"], [])
        for method in ("search", "resolve"):
            with patch("sprut_search.source_http.fetch", return_value=b"<!DOCTYPE html><html>challenge</html>"):
                v = "journals/x/One" if method == "resolve" else "search"
                result = catalog.lookup("dblp", method, v)
                self.assertEqual(result["coverage"][0]["reason"], "html_instead_of_metadata")

    def test_crawl_preserves_exact_origin_and_returns_only_index(self):
        fixture = b'{"timestamp":"20241122030405","url":"https://www.nasa.gov/","status":"200","filename":"DO_NOT_FORWARD"}'
        row, call = self.run_fixture("common_crawl", "capture", "https://www.nasa.gov/", fixture)
        endpoint = urlsplit(call.args[1])
        self.assertEqual(endpoint.hostname, "index.commoncrawl.org")
        self.assertEqual(parse_qs(endpoint.query)["filter"], ["=url:https://www.nasa.gov/"])
        self.assertIn("20241122030405 UTC / HTTP 200", row["locator"])
        with patch("sprut_search.source_http.fetch", return_value=fixture.replace(b"https://www", b"http://www")):
            self.assertEqual(catalog.lookup("common_crawl", "capture", "https://www.nasa.gov/")["status"], "empty")

    def test_repository_specific_oai_checks_id_and_deletion(self):
        ns = "http://www.openarchives.org/OAI/2.0/"
        head = "<identifier>oai:zenodo.org:123</identifier>"
        template = '<OAI-PMH xmlns="%s"><GetRecord><record><header%s>%s</header>%s</record></GetRecord></OAI-PMH>'
        md = ('<metadata><dc:dc xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Fixture</dc:title>'
              '<dc:identifier>https://doi.org/10.1234/sample</dc:identifier><dc:description>DO_NOT_FORWARD</dc:description>'
              '</dc:dc></metadata>')
        raw = (template % (ns, "", head, md)).encode()
        row, _ = self.run_fixture("zenodo", "oai_record", "oai:zenodo.org:123", raw)
        self.assertEqual(row["doi"], "10.1234/sample")
        for fixture, status in [((template % (ns, ' status="deleted"', head, "")).encode(), "empty"),
                                (raw.replace(b"zenodo.org:123", b"zenodo.org:124"), "source_error"),
                                (b'<!DOCTYPE foo [ <!ENTITY bad "x"> ]>' + raw, "source_error"),
                                (f'<OAI-PMH xmlns="{ns}"><error code="idDoesNotExist"/></OAI-PMH>'.encode(), "empty")]:
            with patch("sprut_search.source_http.fetch", return_value=fixture):
                self.assertEqual(catalog.lookup("zenodo", "oai_record", "oai:zenodo.org:123")["status"], status)

    def test_fda_release_keeps_only_manifest_metadata(self):
        fixture = {"results": {"drug": {"label": {"export_date": "2025-02-05", "total_records": 0,
                                                  "partitions": [{"file": "DO_NOT_FORWARD"}]}}}}
        row, call = self.run_fixture("openfda", "release", "drug/label", fixture)
        self.assertEqual((row["value"], row["unit"], row["period"]), (0, "records", "2025-02-05"))
        self.assertEqual(call.args[1], "https://api.fda.gov/download.json")
        with patch("sprut_search.source_http.fetch", return_value=json.dumps(fixture).encode()):
            self.assertEqual(catalog.lookup("openfda", "release", "drug/unknown")["status"], "empty")

    def test_patent_credentials_and_narrow_projection(self):
        fixtures = [
            ("epo_ops", "EP1000000.A1", "SPRUT_EPO_OPS_ACCESS_TOKEN",
             b'<world-patent-data xmlns="urn:epo"><exchange-document country="EP" doc-number="1000000" kind="A1">'
             b'<bibliographic-data><invention-title lang="en">Fixture</invention-title></bibliographic-data>'
             b'<claims>DO_NOT_FORWARD</claims></exchange-document></world-patent-data>'),
            ("uspto", "16123456", "SPRUT_USPTO_API_KEY", {"patentFileWrapperDataBag": [{
                "applicationNumberText": "16123456", "applicationMetaData": {"inventionTitle": "Fixture",
                "filingDate": "2020-01-01", "inventorBag": ["DO_NOT_FORWARD"]}}]}),
        ]
        for source, value, variable, payload in fixtures:
            with self.subTest(source=source), patch.dict(os.environ, {variable: ""}):
                with patch("sprut_search.source_http.fetch") as unused:
                    result = catalog.lookup(source, "resolve", value)
                    self.assertEqual(result["status"], "not_called")
                    self.assertEqual(result["coverage"][0]["reason"], "credential_required")
                    unused.assert_not_called()
                with patch.dict(os.environ, {variable: "test-header-only"}):
                    row, call = self.run_fixture(source, "resolve", value, payload)
                    self.assertIn("test-header-only", str(call.kwargs["headers"]))
                    self.assertNotIn("test-header-only", str(row))
                    self.assertNotIn("test-header-only", call.args[1])

    def test_invalid_inputs_and_manual_tools_make_no_requests(self):
        cases = [("wikidata", "resolve", "Q1/../Q3"), ("dblp", "resolve", "journals/../One"),
                 ("open_library", "resolve", "https://example.org/"), ("openfda", "release", "drug/label?key=hidden"),
                 ("zenodo", "oai_record", "oai:example.org:123")]
        for invalid in ["https://localhost/path", "https://127.0.0.1/", "https://u:p@public.org/", "file:///tmp/data",
                        "https://example.org/*", "https://example.org/answer?key=demo", "https://example.org:8000/"]:
            cases.append(("common_crawl", "capture", invalid))
        with patch("sprut_search.source_http.fetch") as get:
            for source, method, value in cases:
                with self.subTest(source=source, value=value):
                    self.assertEqual(catalog.lookup(source, method, value)["status"], "invalid_input")
            for sid, entry in public.ENTRIES.items():
                for name, op in entry["operations"].items():
                    if op["status"] == "manual_only":
                        report = catalog.lookup(sid, name, op["example"])
                        self.assertFalse(report["coverage"][0]["called"])
                        self.assertEqual(report["status"], "not_called")
            get.assert_not_called()
