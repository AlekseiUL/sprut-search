"""Authored synthetic payloads: no upstream responses or article text shipped."""

import io
import json
import threading
import unittest
from concurrent.futures import CancelledError
from email.message import Message
from unittest.mock import patch
from urllib.error import HTTPError

from sprut_search import source_http, sources
from sprut_search.cancel import current_cancel_event
from sprut_search.source_http import SourceError
from sprut_search.source_jats import parse_passages


def article(grant="https://creativecommons.org/licenses/by/4.0/", body=None):
    body = body or """
    <sec id="s1"><title>Results</title>
    <p>Each orchard plot used three independent thermometers.</p>
    <fig><caption><p>RESTRICTED_FIGURE</p></caption></fig>
    <table-wrap><p>RESTRICTED_TABLE</p></table-wrap>
    <sec><permissions/><p>RESTRICTED_SECTION</p></sec>
    <p>This paragraph embeds a <disp-quote>RESTRICTED_QUOTE</disp-quote>.</p></sec>"""
    return f"""<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta>
    <article-id pub-id-type="pmc">10</article-id><article-id pub-id-type="doi">10.1234/orchard</article-id>
    <title-group><article-title>Orchard sensors</article-title></title-group>
    <contrib-group><contrib contrib-type="author"><name><given-names>June</given-names>
    <surname>Orchard</surname></name></contrib></contrib-group>
    <permissions><copyright-statement>Orchard authors</copyright-statement>
    <license xlink:href="{grant}"/></permissions></article-meta></front>
    <body>{body}</body><floats-group><boxed-text id="box"><p>F1. Each plot identifier is permanent.</p>
    </boxed-text></floats-group><back><p>RESTRICTED_BACK</p></back></article>""".encode()


class PassageTests(unittest.TestCase):
    def test_license_identity_paths_and_prose(self):
        passages = parse_passages(article(), "PMC10", "10.1234/ORCHARD")
        self.assertEqual([p["locator"] for p in passages], ["sec#s1/p[1]", "boxed-text#box/p[1]"])
        self.assertEqual(passages[0]["section"], "Results")
        self.assertEqual(passages[1]["url"], "https://europepmc.org/articles/PMC10#box")
        self.assertIn("June Orchard", passages[1]["attribution"])
        self.assertIn("Orchard authors", passages[1]["attribution"])
        self.assertEqual(passages[1]["license"], "CC BY 4.0")
        self.assertNotIn("RESTRICTED", repr(passages))

    def test_allowlist_rejects_unknown_and_spoofed_grants(self):
        for url in ["https://creativecommons.org/licenses/by-nc/4.0", "https://example.org/cc",
                    "https://creativecommons.org.evil.example/licenses/by/4.0/",
                    "https://creativecommons.org/licenses/by/4.0/?some-query", ""]:
            with self.subTest(url=url), self.assertRaisesRegex(SourceError, "rights_unknown"):
                parse_passages(article(grant=url), "PMC10")
        cc0 = parse_passages(article(grant="http://creativecommons.org/publicdomain/zero/1.0"), "PMC10")
        self.assertEqual(cc0[0]["license"], "CC0 1.0")

    def test_grant_in_body_or_separate_article_has_no_effect(self):
        xml = article().replace(b"<license xlink:href=", b"<license-example xlink:href=")
        with self.assertRaisesRegex(SourceError, "rights_unknown"):
            parse_passages(xml.replace(b"<body>", b'<body><license href="https://creativecommons.org/licenses/by/4.0/"/>'), "PMC10")
        with self.assertRaisesRegex(SourceError, "identity_mismatch"):
            parse_passages(article(), "PMC11")
        with self.assertRaisesRegex(SourceError, "identity_mismatch"):
            parse_passages(article(), "PMC10", "10.1234/another")
        with self.assertRaisesRegex(SourceError, "rights_unknown"):
            parse_passages(article().replace(b"<license xlink", b'<license specific-use="textmining" xlink'), "PMC10")

    def test_notice_and_third_party_box_are_excluded(self):
        raw = article().replace(b"<article xmlns:", b'<article article-type="retraction" xmlns:')
        with self.assertRaisesRegex(SourceError, "editorial_notice"):
            parse_passages(raw, "PMC10")
        raw = article().replace(b'<boxed-text id="box">', b'<boxed-text id="box"><caption><attrib>Another publisher</attrib></caption>')
        self.assertEqual(len(parse_passages(raw, "PMC10")), 1)

    def test_original_with_forward_retraction_cannot_supply_evidence(self):
        for raw in (
            article().replace(b"<title-group>", b'<related-article related-article-type="retraction-forward"/><title-group>'),
            article().replace(b"<article-title>", b"<article-title>RETRACTED: "),
        ):
            with self.subTest(), self.assertRaisesRegex(SourceError, "editorial_notice"):
                parse_passages(raw, "PMC10")

    def test_rejects_untrusted_xml(self):
        for raw in [b"<html/>", b"<article>", b'<!DOCTYPE article [<!ENTITY a "expanded">]>' + article()]:
            with self.subTest(), self.assertRaisesRegex(SourceError, "invalid_xml"):
                parse_passages(raw, "PMC10")

    def test_default_namespace_and_nested_structure(self):
        raw = article(body="<list><list-item><p>This paragraph is part of the list.</p></list-item></list>").replace(
            b"<article xmlns:xlink", b'<article xmlns="urn:test:jats" xmlns:xlink')
        passages = parse_passages(raw, "PMC10")
        self.assertEqual(passages[0]["locator"], "body/list[1]/list-item[1]/p[1]")

    def test_no_fetch_for_paths_or_external_links(self):
        with patch.object(sources, "fetch") as fetch:
            for value in ("https://anything.example/PMC10", "../PMC10", "PMC1/file", "/tmp/file"):
                with self.assertRaises(ValueError):
                    sources.read_passages(value)
            fetch.assert_not_called()


class AdapterTests(unittest.TestCase):
    @patch.object(sources, "fetch_json")
    def test_crossref_projection_and_direction(self, fetch_json):
        fetch_json.return_value = {"message": {"title": ["Notice about <i>Orchard</i> sensors"], "DOI": "10.1234/fix",
             "abstract": "RESTRICTED_ABSTRACT", "link": [{"URL": "RESTRICTED_FILE"}],
             "update-to": [{"type": "correction", "DOI": "10.1234/orchard"}],
             "published": {"date-parts": [[2021, 1]]}, "author": [{"given": "Jo", "family": "Moss"}]}}
        row, = sources.resolve("crossref", "https://doi.org/10.1234/FIX")
        self.assertEqual(row["title"], "Notice about Orchard sensors")
        self.assertEqual(row["year"], 2021)
        self.assertEqual(row["integrity"], "correction_notice")
        self.assertEqual(row["authors"], ["Jo Moss"])
        self.assertEqual(row["relations"], [{"type": "correction", "direction": "update-to", "id": "10.1234/orchard", "source": "Crossref"}])
        self.assertNotIn("RESTRICTED", json.dumps(row))
        self.assertEqual(sources.resolve("crossref", "10.1234/another"), [])

    @patch.object(sources, "fetch_json")
    def test_retracted_original_and_notice_have_opposite_relations(self, fetch_json):
        fetch_json.return_value = {"message": {"DOI": "10.1234/orchard", "title": ["A publication"],
            "updated-by": [{"type": "retraction", "DOI": "10.1234/notice", "source": "publisher"},
                           {"type": "expression_of_concern", "DOI": "10.1234/note"}]}}
        row, = sources.resolve("crossref", "10.1234/orchard")
        self.assertEqual(row["integrity"], "retracted")
        self.assertEqual(row["relations"][0]["direction"], "updated-by")
        self.assertEqual(row["relations"][0]["id"], "10.1234/notice")
        self.assertEqual(row["relations"][0]["source"], "publisher")

    @patch.object(sources, "fetch_json")
    def test_datacite_filter_version_and_related_id(self, fetch_json):
        fetch_json.return_value = {"data": [{"attributes": {"doi": "10.1234/data", "titles": [{"title": "Orchard readings"}],
              "types": {"resourceTypeGeneral": "Dataset"}, "version": "v2", "descriptions": [{"description": "RESTRICTED"}],
              "relatedIdentifiers": [{"relatedIdentifier": "10.1234/article", "relationType": "IsSupplementTo"}]}}]}
        row, = sources.search("datacite", "orchard sensors", 3, "dataset")
        self.assertIn("resource-type-id=dataset", fetch_json.call_args.args[1])
        self.assertEqual(row["kind"], "dataset")
        self.assertEqual(row["version"], "v2")
        self.assertEqual(row["relations"], [{"type": "IsSupplementTo", "id": "10.1234/article"}])
        self.assertNotIn("RESTRICTED", json.dumps(row))

    @patch.object(sources, "fetch_json")
    def test_epmc_must_match_exact_pmid_even_if_service_returns_other_rows(self, fetch_json):
        fetch_json.return_value = {"resultList": {"result": [
            {"source": "MED", "id": "333", "title": "First return", "isOpenAccess": "N"},
            {"source": "MED", "id": "435", "title": "Second return", "pmcid": "PMC789", "isOpenAccess": "Y",
             "pubTypeList": {"pubType": ["Retracted Publication"]}},
        ]}}
        row, = sources.resolve("europe_pmc", "PMID:435")
        self.assertEqual(row["pmid"], "435")
        self.assertEqual(row["pmcid"], "PMC789")
        self.assertEqual(row["open_access"], True)
        self.assertEqual(row["integrity"], "retracted")
        self.assertEqual(sources.resolve("europe_pmc", "PMCID:PMC123"), [])
        self.assertIn("PMCID%3APMC123", fetch_json.call_args.args[1])

    @patch.object(sources, "fetch_json")
    def test_malformed_response_and_empty_are_distinct(self, fetch_json):
        fetch_json.return_value = {"error": "Something unexpected"}
        with self.assertRaisesRegex(SourceError, "invalid_response"):
            sources.search("crossref", "orchard")
        fetch_json.return_value = {"resultList": {"result": []}}
        self.assertEqual(sources.search("europe_pmc", "orchard"), [])
        fetch_json.return_value = None
        self.assertEqual(sources.resolve("datacite", "10.1234/orchard"), [])
        with self.assertRaisesRegex(SourceError, "unavailable"):
            sources.search("crossref", "orchard")
        fetch_json.return_value = {"message": {}}
        with self.assertRaisesRegex(SourceError, "invalid_response"):
            sources.resolve("crossref", "10.1234/orchard")


class TransportTests(unittest.TestCase):
    def test_allowed_destinations_and_size(self):
        for url in ("http://api.crossref.org/works", "https://api.crossref.org.example/works",
                    "https://api.crossref.org/works/10.1234/%2e%2e/%2e%2e/other",
                    "https://api.crossref.org/elsewhere", "https://api.crossref.org:8443/works"):
            with self.assertRaisesRegex(SourceError, "blocked_endpoint"):
                source_http.fetch("crossref", url)
        with self.assertRaisesRegex(SourceError, "response_too_large"):
            source_http._read_limited(io.BytesIO(b"123"), "crossref", 2, float("inf"))
        self.assertEqual(source_http._read_limited(io.BytesIO(b"12"), "crossref", 2, float("inf")), b"12")

    @patch.object(source_http.time, "sleep")
    @patch.object(source_http, "build_opener")
    def test_premature_eof_retries_within_the_existing_budget(self, build, sleep):
        def truncated():
            response = io.BytesIO(b"partial")
            response.length = 20
            return response

        url = source_http.BASE["crossref"]
        opener = build.return_value.open
        opener.side_effect = [truncated(), io.BytesIO(b"complete")]
        self.assertEqual(source_http.fetch("crossref", url), b"complete")
        self.assertEqual(opener.call_count, 2)
        opener.reset_mock()
        opener.side_effect = [truncated(), truncated()]
        with self.assertRaisesRegex(SourceError, "unavailable"):
            source_http.fetch("crossref", url)
        self.assertEqual(opener.call_count, 2)

    @patch.object(source_http, "build_opener")
    def test_429_honours_retry_after_across_calls(self, build):
        url = source_http.BASE["crossref"]
        headers = Message()
        headers["Retry-After"] = "15"
        op = build.return_value
        op.open.side_effect = HTTPError(url, 429, "rate", headers, io.BytesIO(b"private"))
        with patch.dict(source_http._cooldowns, {}, clear=True):
            for reason in ("rate_limited", "cooldown"):
                with self.assertRaisesRegex(SourceError, reason):
                    source_http.fetch("crossref", url)
        self.assertEqual(op.open.call_count, 1)

    @patch.object(source_http, "build_opener")
    def test_http_404_and_invalid_json(self, build):
        op = build.return_value
        url = source_http.BASE["crossref"] + "/10.1234/example"
        op.open.side_effect = HTTPError(url, 404, "missing", Message(), io.BytesIO(b"confidential"))
        self.assertIsNone(source_http.fetch_json("crossref", url))
        op.open.side_effect = None
        op.open.return_value = io.BytesIO(b"HTML or malformed private contents")
        with self.assertRaisesRegex(SourceError, "^crossref: invalid_response$"):
            source_http.fetch_json("crossref", url)

    @patch.object(source_http.time, "sleep")
    @patch.object(source_http, "build_opener")
    def test_cancel_stops_retry(self, build, sleep):
        event = threading.Event()
        token = current_cancel_event.set(event)
        self.addCleanup(current_cancel_event.reset, token)
        sleep.side_effect = lambda _: event.set()
        op = build.return_value
        url = source_http.BASE["datacite"]
        op.open.side_effect = HTTPError(url, 503, "unavailable", Message(), io.BytesIO(b""))
        with self.assertRaises(CancelledError):
            source_http.fetch("datacite", url)
        self.assertEqual(op.open.call_count, 1)


if __name__ == "__main__":
    unittest.main()
