"""Exercise the transport boundary and budget for a second discovery query."""
import io
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from sprut_search import interpret, sources
from sprut_search.engine import Engine


class PilotRuns(unittest.TestCase):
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
