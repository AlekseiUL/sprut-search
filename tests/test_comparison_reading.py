"""A late second DOI must not cost the first article's separately fetched evidence."""
import io
import json
from email.message import Message
from threading import Event
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import unquote

from sprut_search import source_http
from sprut_search.brief import brief_report
from sprut_search.cancel import CancelledError, current_cancel_event
from sprut_search.engine import Engine
from test_article_tables import TABLE
from test_sources import article


FAST = "10.1234/orchard"
PEER = "10.1234/station"
TEXT = "We measured a ring diameter of 42 μas in our sample."


def compare(first, second):
    return f"What ring diameter was reported in {first} versus {second}?"


class SourceReplay:
    """Exercise the transport, metadata parsers and XML reader with a deterministic socket clock."""

    def __init__(self, *, collision=False, slow_datacite=False, correction=False, xml=None, cancel=None):
        self.clock = 100.0
        self.urls = []
        self.collision = collision
        self.slow_datacite = slow_datacite
        self.correction = correction
        self.cancel = cancel
        self.xml = xml or article(body=f'<sec id="r"><title>Results</title><p>{TEXT}</p>{TABLE}</sec>')

    def open(self, request, timeout):
        url = unquote(request.full_url)
        self.urls.append(url)
        stalled = (PEER in url and not self.collision) or (
            self.slow_datacite and FAST in url and "datacite.org" in url)
        if stalled:
            self.clock += timeout
            raise TimeoutError("fixture reached the supplied socket timeout")
        if url.endswith("fullTextXML"):
            if self.cancel:
                self.cancel.set()
            return io.BytesIO(self.xml)
        if "/search?" in url:
            doi = FAST if FAST in url else PEER
            row = dict(source="MED", id="101", doi=doi, pmcid="PMC10", title="Orchard sensors")
            return io.BytesIO(json.dumps({"resultList": {"result": [row]}}).encode())
        if self.correction and FAST in url and "datacite.org" in url:
            attributes = dict(doi=FAST, titles=[{"title": "Correction: Orchard sensors"}],
                              types={"resourceType": "Correction", "resourceTypeGeneral": "Text"})
            return io.BytesIO(json.dumps({"data": {"attributes": attributes}}).encode())
        raise HTTPError(url, 404, "missing", Message(), None)

    def run(self, first=FAST, second=PEER, engine=None):
        with patch.object(source_http, "build_opener", return_value=self), \
                patch.object(source_http.time, "monotonic", side_effect=lambda: self.clock):
            return (engine or Engine()).research(compare(first, second), budget_seconds=4)


class ComparisonReadingTests(TestCase):
    def test_separately_retrieved_result_survives_slow_peer_in_both_orders(self):
        for first, second in ((FAST, PEER), (PEER, FAST)):
            with self.subTest(first=first):
                sources = SourceReplay()
                engine = Engine()
                report = sources.run(first, second, engine)
                self.assertEqual(report["status"], "partial")
                self.assertLessEqual(sources.clock, 104)
                self.assertEqual(report["http_requests"], len(sources.urls))
                self.assertLessEqual(len(sources.urls), 12)
                self.assertEqual(len(report["evidence"]), 1, "The independent archive fetch must survive the slow DOI.")
                passage, = report["evidence"]
                self.assertEqual((passage["record_id"], passage["read_scope"], passage["text"]),
                                 ("doi:" + FAST, "fulltext_passage", TEXT))
                self.assertEqual(passage["locator"], "sec#r/p[1]")
                self.assertIn("June Orchard", passage["attribution"])
                self.assertEqual(passage["license"], "CC BY 4.0")
                saved = engine.read_evidence(report["run_id"], passage["evidence_id"])
                self.assertEqual(saved["evidence"], passage)
                brief = brief_report(report)
                missing = next(row for row in brief["sources"] if row["doi"] == PEER)
                self.assertEqual(missing["status"], "unresolved_identifier")
                self.assertIn(PEER, " ".join(brief["gaps"]))
                self.assertTrue(any(row["reason"].endswith("time_budget_exhausted") for row in missing["lookup"]))
                self.assertEqual([row["doi"] for row in report["available_tables"]], [FAST])
                self.assertEqual([r["doi"] for r in brief["sources"]], [first, second])
                self.assertEqual(sum(url.endswith("/fullTextXML") for url in sources.urls), 1)
                if first == FAST:
                    self.assertLess(next(i for i, url in enumerate(sources.urls) if url.endswith("fullTextXML")),
                                    next(i for i, url in enumerate(sources.urls) if PEER in url))

    def test_fetches_open_primary_before_a_slow_supplemental_metadata_index(self):
        for pair in ((FAST, PEER), (PEER, FAST)):
            with self.subTest(pair=pair):
                sources = SourceReplay(slow_datacite=True)
                report = sources.run(*pair)
                self.assertEqual([e["text"] for e in report["evidence"]], [TEXT])
                self.assertLessEqual(sources.clock, 104)
                self.assertLess(next(i for i, u in enumerate(sources.urls) if u.endswith("fullTextXML")),
                                next(i for i, u in enumerate(sources.urls) if FAST in u and "datacite.org" in u))

    def test_shared_archive_identifier_discards_staged_text_and_tables_before_delivery(self):
        sources = SourceReplay(collision=True)
        engine = Engine()
        result = sources.run(engine=engine)
        self.assertTrue(any(url.endswith("fullTextXML") for url in sources.urls))
        self.assertEqual([s["status"] for s in result["answer_context"]["compared_sources"]],
                         ["identity_conflict"] * 2)
        self.assertEqual(result["evidence"], [])
        self.assertEqual(result["claims"], [])
        self.assertFalse(result.get("review_passages"))
        self.assertFalse(result.get("available_tables"))
        self.assertNotIn(result["run_id"], engine._evidence)

    def test_editorial_notice_from_later_metadata_suppresses_provisional_read(self):
        sources = SourceReplay(correction=True)
        result = sources.run()
        self.assertTrue(any(url.endswith("fullTextXML") for url in sources.urls))
        self.assertEqual(result["records"][0]["integrity"], "correction_notice")
        self.assertEqual(result["evidence"], [])
        self.assertFalse(result.get("review_passages"))
        self.assertFalse(result.get("available_tables"))

    def test_wrong_article_or_unknown_rights_never_releases_content(self):
        for xml in (article().replace(FAST.encode(), b"10.1234/other"), article(grant="https://example.org")):
            with self.subTest(xml=xml[:80]):
                report = SourceReplay(xml=xml).run()
                self.assertEqual(report["evidence"], [])
                self.assertFalse(report.get("review_passages"))
                self.assertFalse(report.get("available_tables"))

    def test_cancellation_during_staged_read_stops_before_second_doi(self):
        event = Event()
        token = current_cancel_event.set(event)
        try:
            sources = SourceReplay(cancel=event)
            engine = Engine()
            with self.assertRaises(CancelledError):
                sources.run(engine=engine)
            self.assertFalse(any(PEER in url for url in sources.urls))
            self.assertFalse(engine._evidence)
        finally:
            current_cancel_event.reset(token)

    def test_peer_attempt_reserve_does_not_refill_the_shared_quota(self):
        url = source_http.BASE["crossref"] + "/10.1234/pacing"

        @source_http.bounded_run
        def check():
            with source_http.reserve_for_second_study(True):
                for _ in range(6):
                    source_http.fetch("crossref", url)
                with self.assertRaisesRegex(source_http.SourceError, "study_request_budget_exhausted"):
                    source_http.fetch("crossref", url)
            for _ in range(6):
                source_http.fetch("crossref", url)
            with self.assertRaisesRegex(source_http.SourceError, "budget_exhausted"):
                source_http.fetch("crossref", url)
            return {}

        sources = SourceReplay()
        with patch.object(source_http, "build_opener", return_value=sources):
            self.assertEqual(check()["http_requests"], 12)
            self.assertEqual(len(sources.urls), 12)
