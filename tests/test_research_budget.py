"""One source-request budget across routes, with evidence preserved at expiry."""
import io
import json
import unittest
from contextlib import redirect_stdout
from email.message import Message
from importlib.util import find_spec
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from sprut_search import source_http, sources
from sprut_search.cli import main
from sprut_search.engine import Engine
from test_comparison_dois import FIRST, QUESTION, SECOND, resolve_example
from test_research_routes import ORIG, PAIR, paper


class BudgetTests(unittest.TestCase):
    def test_two_dois_share_the_same_budget_and_keep_the_first_citable_finding(self):
        clock = Mock(return_value=100)

        def resolve(provider, doi):
            self.assertEqual((provider, doi), ("crossref", FIRST))
            record = resolve_example(provider, doi)
            clock.return_value = 103
            return record

        with patch.object(source_http.time, "monotonic", clock), patch.object(sources, "resolve", side_effect=resolve):
            report = Engine().research(QUESTION, budget_seconds=3)
        left, right = report["answer_context"]["compared_sources"]
        self.assertEqual(report["status"], "partial")
        self.assertEqual((left["doi"], left["status"]), (FIRST, "cited_finding"))
        self.assertEqual((right["doi"], right["status"]), (SECOND, "unresolved_identifier"))
        passage, = report["evidence"]
        self.assertEqual((passage["url"], passage["locator"]), ("https://doi.org/" + FIRST, "abstract/p[1]"))
        self.assertIn(SECOND, report["gaps"][-1])
        self.assertIn("3 s", report["gaps"][-1])

    def test_named_pair_skips_second_lookup_after_expiry(self):
        clock = Mock(return_value=100)
        def first_page(*args):
            clock.return_value = 105
            return {"message": {"items": []}}
        with patch.object(source_http.time, "monotonic", clock), patch.object(sources, "fetch_json", side_effect=first_page) as fetch:
            report = Engine().research(PAIR, budget_seconds=5)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(report["coverage"][-1]["reason"], "time_budget_exhausted")
        self.assertEqual(report["status"], "partial")

    def test_time_limit_does_not_turn_an_unchecked_replication_into_a_question_for_the_user(self):
        clock = Mock(return_value=100)
        def original(*args):
            clock.return_value = 104
            return {"message": paper(ORIG, "First study", ["Avery", "Green"], 2014)}
        with patch.object(source_http.time, "monotonic", clock), patch.object(sources, "fetch_json", side_effect=original):
            report = Engine().research("Найди прямую репликацию работы DOI:" + ORIG, budget_seconds=4)
        self.assertEqual(report["status"], "partial")
        self.assertIsNone(report["clarification"])
        self.assertEqual(report["study_pair"]["original"], "doi:" + ORIG)
        self.assertIn("crossref.replication", report["gaps"][-1])

    def test_retry_that_would_cross_the_deadline_is_skipped(self):
        clock = Mock(return_value=100)
        def unavailable(request, timeout):
            self.assertEqual(timeout, 1)
            clock.return_value = 100.9
            raise HTTPError(request.full_url, 503, "unavailable", Message(), io.BytesIO())
        with patch.dict(source_http._next_request, clear=True), \
                patch.object(source_http.time, "monotonic", clock), patch.object(source_http.time, "sleep") as sleep, \
                patch.object(source_http, "build_opener") as build:
            build.return_value.open.side_effect = unavailable
            report = Engine().research("How many rows does the OpenML iris dataset ID 61 contain?", budget_seconds=1)
        self.assertEqual(report.get("source"), "openml")
        self.assertEqual(report["http_requests"], 1)
        self.assertTrue(report["coverage"][0]["called"])
        self.assertEqual(report["coverage"][0]["reason"], "time_budget_exhausted")
        self.assertFalse(any(call.args[0] > 0 for call in sleep.call_args_list))

    def test_budget_shorter_than_required_arxiv_pacing_skips_the_request(self):
        with patch.object(source_http, "build_opener") as build, patch.object(source_http.time, "sleep") as sleep:
            report = Engine().research("Look up arXiv:2601.12345", budget_seconds=1)
        self.assertEqual((report.get("source"), report["status"], report["http_requests"]), ("arxiv", "partial", 0))
        self.assertFalse(report["coverage"][0]["called"])
        build.assert_not_called()
        sleep.assert_not_called()

    def test_validation_and_cli(self):
        for value in (0, -1, 66, True, 1.5, "5"):
            with self.subTest(value=value), patch.object(source_http, "build_opener") as build:
                report = Engine().research(QUESTION, budget_seconds=value)
                self.assertEqual((report["status"], report["http_requests"]), ("invalid_input", 0))
                build.assert_not_called()
        for value, expected in ((0, 64), (1, 0), (65, 0)):
            with self.subTest(value=value), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["research", QUESTION, "--dry-run", "--format", "json",
                                       "--budget-seconds", str(value)]), expected)
                self.assertEqual(json.loads(output.getvalue())["http_requests"], 0)


@unittest.skipUnless(find_spec("mcp"), "Install .[mcp] to test MCP")
class BudgetMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_research_alone_exposes_the_validated_budget(self):
        from mcp.shared.memory import create_connected_server_and_client_session
        from sprut_search.mcp import create_server

        async with create_connected_server_and_client_session(create_server(Engine("offline"))) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            field = tools["research"].inputSchema["properties"]["budget_seconds"]
            self.assertEqual((field["minimum"], field["maximum"]), (1, 65))
            self.assertNotIn("budget_seconds", tools["search"].inputSchema["properties"])
            ok = await client.call_tool("research", {"question": QUESTION, "budget_seconds": 5, "dry_run": True})
            self.assertFalse(ok.isError)
            self.assertEqual(ok.structuredContent["http_requests"], 0)
            invalid = await client.call_tool("research", {"question": QUESTION, "budget_seconds": 66})
            self.assertTrue(invalid.isError)
