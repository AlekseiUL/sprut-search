"""Exercise the transport boundary and budget for a second discovery query."""
import io
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from sprut_search import interpret, sources
from sprut_search.engine import Engine
from test_engine import COPY, PASSAGE, QUESTION


class PilotRuns(unittest.TestCase):
    def test_temporarily_unavailable_copy_can_use_one_independent_archive(self):
        def resolve(source, identifier):
            return [COPY] if source == "europe_pmc" else []
        with patch.object(sources, "resolve", side_effect=resolve), patch.object(sources, "read_pmc_copy",
                return_value=[PASSAGE]) as archive:
            with patch.object(sources, "read_passages", side_effect=sources.SourceError("europe_pmc", "timeout")):
                r = Engine().research(QUESTION, identifier=COPY["doi"])
            self.assertEqual(len(r["evidence"]), 1)
            archive.assert_called_once_with(COPY["pmcid"], expected_doi=COPY["doi"])
            self.assertTrue(any(c["provider"] == "pmc" and c["status"] == "ok" for c in r["coverage"]))
            archive.reset_mock()
            with patch.object(sources, "read_passages", side_effect=sources.SourceError("europe_pmc", "rights_unknown")):
                self.assertFalse(Engine().research(QUESTION, identifier=COPY["doi"])["evidence"])
            archive.assert_not_called()
    def test_marked_private_or_offline_input_is_stopped_before_routing(self):
        with patch("sprut_search.source_http.build_opener") as network:
            original = "Our unpublished measurements include an internal DOI 10.9999/private. Compare green roofs."
            r = Engine().research(original, query_en="green roof runoff")
            self.assertEqual(r["status"], "needs_clarification")
            self.assertNotIn("10.9999/private", str(r))
            r = Engine().catalog("openml", "search_name", "[private] research subject")
            self.assertEqual(r["status"], "needs_clarification")
            self.assertEqual(r["http_requests"], 0)
            self.assertFalse(r["coverage"][0]["called"])
            r = Engine().research("Только офлайн. Что означает F1 в FAIR?")
            self.assertEqual(r["profile"], "offline")
            network.assert_not_called()

    def test_malformed_trial_id_gets_clarification_before_search(self):
        for q in ("Find NCT12ABC in the study registry", "Сравни NCT00000001 и NCT00000002"):
            with self.subTest(q=q), patch("sprut_search.source_http.build_opener") as network:
                result = Engine().research(q)
                self.assertEqual(result["status"], "needs_clarification")
                network.assert_not_called()

    def test_common_privacy_labels_web_opt_out_and_explicit_trial_reference(self):
        with patch("sprut_search.source_http.build_opener") as network:
            for question in ("Confidential: look up the sample FICTIVIUM-456.",
                             "Конфиденциально — проверь данные опыта ФИКСТУРА-457."):
                self.assertEqual(Engine().search(question)["status"], "needs_clarification")
            self.assertEqual(Engine().research("Find comparable studies. Do not search the web.")["profile"], "offline")
            ref = Engine("offline").research("Are results posted for this trial?", identifier="NCT01206062")
            self.assertEqual((ref["source"], ref["method"]), ("clinicaltrials", "results_status"))
            self.assertEqual(Engine("offline").resolve("NCT01206062")["source"], "clinicaltrials")
            network.assert_not_called()
    def test_online_terms_and_offline_identifier_at_the_http_boundary(self):
        marker = "unpublished-synthetic-91"
        calls = []

        def open_request(request, timeout):
            calls.append(request)
            body = (b'{"message":{"items":[]}}' if urlsplit(request.full_url).hostname == "api.crossref.org"
                    else b'{"resultList":{"result":[]}}')
            return io.BufferedReader(io.BytesIO(body))

        public = "How do green roofs affect water runoff?"
        public_terms = "green roofs water runoff"
        with patch("sprut_search.source_http.build_opener") as build:
            build.return_value.open.side_effect = open_request
            # The calling agent has rewritten the question before invoking the tool.
            Engine().research(public, query_en=public_terms)
            self.assertEqual(len(calls), 2)
            for request in calls:
                params = parse_qs(urlsplit(request.full_url).query)
                self.assertEqual(params.get("query.bibliographic", params.get("query")), [public_terms])
                self.assertIsNone(request.data)
            calls.clear()
            private = f"{public} Internal DOI 10.9999/{marker}"
            report = Engine().research(private, query_en=public_terms, profile="offline")
            self.assertEqual(report["plan"]["identifier"], f"10.9999/{marker}")
            self.assertEqual(calls, [])
            self.assertEqual(Engine("offline").research(private, profile="free-only")["status"], "not_called")
            self.assertEqual(calls, [])

    def test_alternate_request_keeps_selection_and_obeys_provider_state(self):
        question = "How does runoff change after summer storms?"
        plan = interpret.plan(question)
        plan["fallback_query"] = "summer storms"
        wrong = dict(provider="crossref", title="Indoor building temperatures",
                     doi="10.9999/unrelated", source_url="https://example.org/fixture")

        def search(provider, query, *args):
            return [wrong] if query == plan["fallback_query"] else []

        with patch.object(interpret, "plan", return_value=plan), patch.object(sources, "search", side_effect=search):
            report = Engine().search(question)
            self.assertEqual([c["operation"] for c in report["coverage"]], ["search", "search", "search_alternate"])
            self.assertEqual(report["records"], [])
        with patch.object(interpret, "plan", return_value=plan), patch.object(sources, "search",
                side_effect=sources.SourceError("crossref", "rate_limited")) as api:
            report = Engine().search(question)
            self.assertEqual(api.call_count, 2)
            self.assertEqual(report["status"], "source_error")
