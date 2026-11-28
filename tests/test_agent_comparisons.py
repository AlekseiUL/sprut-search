"""What a researcher receives at the decision and answer steps of a comparison."""
import json
from importlib.util import find_spec
from unittest import IsolatedAsyncioTestCase, TestCase, skipUnless
from unittest.mock import patch

from sprut_search import sources
from sprut_search.brief import brief_report
from sprut_search.engine import Engine
from sprut_search.report import answer_context
from test_article_tables import DOI, article, resolve_doi
from test_comparison_dois import FIRST, QUESTION, SECOND, resolve_example


class ComparisonDeliveryTests(TestCase):
    def test_comparison_has_separate_citations_and_instructions_for_derived_numbers(self):
        with patch.object(sources, "resolve", side_effect=resolve_example):
            run = Engine().research(QUESTION)
        brief = brief_report(run)
        self.assertEqual(brief["result"], "individual_findings")
        self.assertIn("direction and magnitude", brief["next_check"])
        self.assertIn("denominator", brief["next_check"])
        for finding, doi in zip(brief["findings"], (FIRST, SECOND)):
            passage, = finding["evidence"]
            self.assertEqual(passage["record_id"], "doi:" + doi)
            self.assertEqual(passage["url"], "https://doi.org/" + doi)

    def test_an_unlinked_second_passage_cannot_authorize_a_cross_study_comparison(self):
        with patch.object(sources, "resolve", side_effect=resolve_example):
            run = Engine().research(QUESTION)
        run["claims"] = [claim for claim in run["claims"] if claim["record_id"] == "doi:" + FIRST]
        run["answer_context"] = answer_context(run)
        self.assertEqual(run["answer_context"]["compared_sources"][1]["evidence_ids"], [])
        brief = brief_report(run)
        self.assertEqual(brief["result"], "incomplete_comparison")
        self.assertEqual(len(brief["findings"]), 1)
        self.assertIn("remains open", brief["next_check"])
        self.assertIn(SECOND, " ".join(brief["gaps"]))


@skipUnless(find_spec("mcp"), "Install .[mcp] to test MCP")
class AgentCallsTests(IsolatedAsyncioTestCase):
    async def test_known_cell_labels_from_help_work_without_an_index_call(self):
        from mcp.shared.memory import create_connected_server_and_client_session
        from sprut_search.mcp import create_server
        from sprut_search.mcp_client import dispatch
        from test_article_tables import TABLE

        async with create_connected_server_and_client_session(create_server(Engine())) as client:
            _, help_info = await dispatch(client, "", ["help", "read_table"], "sprut-search-call")
            example = help_info["input_schema"]["examples"][1]
            self.assertEqual(set(example), {"doi", "table", "row", "column"})
            payload = dict(example, doi=DOI, row="Summer / North")
            with patch.object(sources, "resolve", side_effect=resolve_doi), patch.object(
                    sources, "fetch", return_value=article(body=TABLE)) as load:
                code, result = await dispatch(client, "", ["--brief", "read_table", json.dumps(payload)], "call")
            self.assertEqual((code, result["result"]), (0, "reported_cell"))
            ev = result["findings"][0]["evidence"][0]
            self.assertEqual(ev["table"]["value"], "-0.5 (0.1)")
            self.assertIn("upstream control", ev["table"]["note"])
            load.assert_called_once()

    async def test_disputed_number_carries_the_reported_group_units_and_uncertainty_on_its_citation(self):
        from mcp.shared.memory import create_connected_server_and_client_session
        from sprut_search.mcp import create_server
        from sprut_search.mcp_client import dispatch

        source = "In group A, mean height was 12 ± 2 cm (SD)."
        body = f'<sec id="r"><title>Results</title><p>{source}</p></sec>'
        async with create_connected_server_and_client_session(create_server(Engine())) as client:
            with patch.object(sources, "resolve", side_effect=resolve_doi), patch.object(
                    sources, "fetch", return_value=article(body=body)):
                for draft, verdict in ((source, "supports"), (source.replace("12", "17"), "contradicts"),
                                       (source.replace("group A", "group B"), "insufficient")):
                    with self.subTest(draft=draft):
                        _, result = await dispatch(client, "", ["--brief", "verify_claim",
                                                   json.dumps({"doi": DOI, "claim": draft})], "call")
                        self.assertEqual(result["verdict"], verdict)
                        if verdict == "insufficient":
                            self.assertFalse(result["findings"])
                            self.assertNotIn("quantitative_context", json.dumps(result))
                        else:
                            ev = result["findings"][0]["evidence"][0]
                            q = ev["quantitative_context"]
                            self.assertEqual((q["statement"], q["point_estimate"], q["plus_minus"], q["unit"]),
                                             (source, "12", "2", "cm"))
                            self.assertIn("group A", q["population_or_group"])
                            self.assertTrue(q["uncertainty_explicit"] and ev["url"] and ev["locator"])
