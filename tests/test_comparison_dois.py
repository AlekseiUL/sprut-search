"""Evidence, coverage and privacy for two explicitly compared DOI records."""
import json
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, TestCase, skipUnless
from unittest.mock import patch

from sprut_search import sources
from sprut_search.engine import Engine, invoke
from sprut_search.report import markdown
from test_open_article import GRANT, deposit

FIRST, SECOND = "10.1234/north", "10.1234/south"
QUESTION = f"What ring diameter was reported in {FIRST} versus {SECOND}?"


def resolve_example(provider, doi):
    if provider != "crossref":
        return []
    radius = "42" if doi == FIRST else "50"
    return [sources._crossref(deposit(DOI=doi, title=["Ring diameter study"],
            abstract=f"<jats:p>We measured a ring diameter of {radius} μas in our sample.</jats:p>"))]


class ComparisonTests(TestCase):
    def test_both_sources_are_located_and_do_not_establish_a_cross_study_claim(self):
        with patch.object(sources, "resolve", side_effect=resolve_example), patch(
                "sprut_search.engine.invoke", wraps=invoke) as requests:
            e = Engine()
            report = e.research(QUESTION, limit=2)
        self.assertEqual(len({call.args[4] for call in requests.call_args_list}), 1)
        self.assertEqual(report["status"], "ok")
        context = report["answer_context"]
        self.assertEqual(context["result"], "individual_findings")
        self.assertEqual([s["doi"] for s in context["compared_sources"]], [FIRST, SECOND])
        for row, expected in zip(context["compared_sources"], ("42 μas", "50 μas")):
            self.assertEqual(row["status"], "cited_finding")
            evid, = row["evidence_ids"]
            source = e.read_evidence(report["run_id"], evid)["evidence"]
            self.assertIn(expected, source["text"])
            self.assertEqual(source["record_id"], row["record_id"])
        self.assertEqual(len(report["claims"]), 2)

    def test_partial_comparison_keeps_unresolved_doi_and_first_evidence(self):
        def resolve(provider, doi):
            return resolve_example(provider, doi) if doi == FIRST else []
        with patch.object(sources, "resolve", side_effect=resolve):
            report = Engine().research(QUESTION)
        self.assertEqual(report["status"], "partial")
        context = report["answer_context"]
        self.assertEqual(context["result"], "incomplete_comparison")
        left, right = context["compared_sources"]
        self.assertTrue(left["evidence_ids"])
        self.assertEqual((right["doi"], right["status"], right["evidence_ids"]), (SECOND, "unresolved_identifier", []))
        self.assertIn("https://doi.org/" + SECOND, markdown(report))
        self.assertEqual({r["provider"] for r in right["lookup"]}, {"crossref", "datacite", "europe_pmc"})

    def test_ru_translated_words_locate_only_manual_leads_and_rights_are_per_record(self):
        q = f"Сопоставь диаметр кольца в {FIRST} и {SECOND}."
        def resolve(provider, doi):
            if provider != "crossref" or doi == FIRST:
                return resolve_example(provider, doi)
            return [sources._crossref(deposit(DOI=doi, license=[dict(GRANT, URL="https://example.org/restricted")]))]
        with patch.object(sources, "resolve", side_effect=resolve):
            report = Engine().research(q, query_en="ring diameter")
        first, second = report["answer_context"]["compared_sources"]
        self.assertEqual((first["status"], bool(first["review_locators"])), ("passages_for_review", True))
        self.assertEqual(second["status"], "metadata_only")
        self.assertEqual(report["evidence"], [])
        self.assertTrue(all(p["record_id"] == first["record_id"] for p in report["review_passages"]))

    def test_offline_and_dry_run_never_read_online_or_disclose_private_input(self):
        with TemporaryDirectory() as tmp:
            engine = Engine(library=Path(tmp, "library.sqlite"))
            with patch.object(sources, "resolve", side_effect=resolve_example):
                engine.resolve(FIRST)
            with patch.object(sources, "resolve") as network, patch.object(sources, "read_open_article") as archive:
                offline = engine.research(QUESTION, query_en="offline only")
                left, right = offline["answer_context"]["compared_sources"]
                self.assertEqual((left["status"], right["status"], offline["profile"]),
                                 ("metadata_only", "unresolved_identifier", "offline"))
                self.assertEqual(offline["evidence"], [])
                planned = engine.research(QUESTION, dry_run=True)
                self.assertEqual([r["status"] for r in planned["answer_context"]["compared_sources"]],
                                 ["planned", "planned"])
                self.assertEqual(planned["status"], "ok")
                for report in (engine.research("Private: " + QUESTION), engine.research(QUESTION, query_en="a@b.test")):
                    self.assertEqual(report["status"], "needs_clarification")
                    self.assertIsNone(report["question"])
                    self.assertNotIn("compared_sources", report["answer_context"])
                network.assert_not_called()
                archive.assert_not_called()

    def test_unscoped_mixed_or_three_refs_keep_the_existing_clarification(self):
        with patch.object(sources, "resolve") as network:
            for q in (f"Tell me about {FIRST} and {SECOND}", f"Compare {FIRST} and PMID:12345",
                      QUESTION + " and 10.1234/third", QUESTION + " and NCT12345678"):
                self.assertEqual(Engine().research(q)["status"], "needs_clarification")
            self.assertEqual(Engine().research(QUESTION, limit=1)["status"], "needs_clarification")
            network.assert_not_called()


@skipUnless(find_spec("mcp"), "Install .[mcp] to test MCP")
class ComparisonMCPTests(IsolatedAsyncioTestCase):
    async def test_one_shot_client_preserves_coverage_for_both_dois(self):
        from mcp.shared.memory import create_connected_server_and_client_session
        from sprut_search.mcp import create_server
        from sprut_search.mcp_client import dispatch
        async with create_connected_server_and_client_session(create_server(Engine("offline"))) as client:
            code, result = await dispatch(client, "", ["research", json.dumps({"question": QUESTION})], "sprut-search-call")
        self.assertEqual(code, 0)
        self.assertEqual([d["doi"] for d in result["answer_context"]["compared_sources"]], [FIRST, SECOND])
        self.assertEqual(result["http_requests"], 0)
