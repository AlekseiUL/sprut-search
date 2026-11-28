"""The one-shot brief preserves the difference between an answer, a reading lead and a gap."""
import json
from importlib.util import find_spec
from unittest import IsolatedAsyncioTestCase, TestCase, skipUnless
from unittest.mock import patch

from sprut_search import sources
from sprut_search.brief import brief_report
from sprut_search.engine import Engine
from sprut_search.report import answer_context
from test_article_tables import DOI, TABLE, article, resolve_doi
from test_comparison_dois import FIRST, QUESTION, SECOND, resolve_example
from test_scientific_answer import run_with_passage


class BriefTests(TestCase):
    def test_comparison_delivers_verified_first_value_and_names_missing_second(self):
        def resolve(provider, doi):
            return resolve_example(provider, doi) if doi == FIRST else []
        with patch.object(sources, "resolve", side_effect=resolve):
            run = Engine().research(QUESTION)
        run["records"][0]["abstract"] = "UNUSED METADATA " * 4000
        brief = brief_report(run)
        self.assertLess(len(json.dumps(brief)), len(json.dumps(run)) / 10)
        self.assertEqual((brief["status"], brief["result"]), ("partial", "incomplete_comparison"))
        finding, = brief["findings"]
        passage, = finding["evidence"]
        for key in ("locator", "text", "url", "attribution", "license_url"):
            self.assertEqual(passage[key], run["evidence"][0][key])
        self.assertEqual(passage["read_scope"], "abstract_passage")
        self.assertIn("42 μas", passage["text"])
        left, right = brief["sources"]
        self.assertEqual((left["doi"], left["status"]), (FIRST, "cited_finding"))
        self.assertEqual((right["doi"], right["status"]), (SECOND, "unresolved_identifier"))
        self.assertEqual(right["publisher_url"], "https://doi.org/" + SECOND)
        self.assertIn(SECOND, " ".join(brief["gaps"]))

    def test_table_cell_and_index_keep_axes_units_notes_and_primary_locator(self):
        with patch.object(sources, "resolve", side_effect=resolve_doi), patch.object(
                sources, "fetch", return_value=article(body=TABLE)):
            idx = brief_report(Engine().read_table(DOI))
            run = Engine().read_table(DOI, row="Summer / North", column="Maximum / Δ°C (95% CI)", table="Table 4")
        self.assertEqual(idx["result"], "table_index")
        self.assertTrue(idx["available_tables"][0]["columns"])
        self.assertFalse(idx["findings"])
        brief = brief_report(run)
        ev = brief["findings"][0]["evidence"][0]
        self.assertEqual(ev["table"], run["cell"])
        self.assertIn("note", ev["table"])
        self.assertTrue(ev["locator"] and ev["url"] and ev["license_url"])
        self.assertNotIn("available_tables", brief)

    def test_contradiction_retains_source_words_and_tested_claim_separately(self):
        run = run_with_passage()
        run.update(operation="verify_claim", claims=[], verdict="contradicts", reason="opposite_direction",
                   question="The opposite claim.", explanation="The study reports the opposite.")
        run["evidence"][0]["context"] = [{"text": "Only in the tested group.", "locator": "p[1]"}]
        run["answer_context"] = answer_context(run)
        brief = brief_report(run)
        evidence = brief["findings"][0]["evidence"][0]
        self.assertEqual((brief["tested_claim"], brief["verdict"]), (run["question"], "contradicts"))
        self.assertEqual(evidence["context"], run["evidence"][0]["context"])
        self.assertEqual(evidence["text"], run["evidence"][0]["text"])

    def test_insufficient_passages_remain_manual_even_if_held_in_evidence(self):
        run = run_with_passage()
        run.update(operation="verify_claim", status="partial", claims=[], verdict="insufficient",
                   gaps=["The group and period could not both be matched."])
        run["evidence"][0]["context"] = [{"text": "Long qualifier. " * 200, "locator": "p[2]"}]
        run["answer_context"] = answer_context(run)
        brief = brief_report(run)
        self.assertEqual((brief["findings"], brief["gaps"]), ([], run["gaps"]))
        self.assertNotIn("tested_claim", brief)
        lead, = brief["manual_review"]
        self.assertIn("handoff", lead)
        self.assertNotIn("text", lead)
        self.assertEqual(lead["url"], run["evidence"][0]["url"])

    def test_catalog_observation_keeps_provider_units_and_identifiers(self):
        record = dict(record_id="catalog:event", read_scope="structured_observation", value=0, unit="km",
                      source_url="https://example.org/event", uncertainty=0.5, period="2020-2021")
        run = dict(operation="research", status="ok", answer_scope="catalog_record", records=[record],
                   answer_context={"result": "catalog_record"}, evidence=[], claims=[], gaps=[])
        brief = brief_report(run)
        self.assertEqual(brief["findings"], [])
        self.assertEqual(brief["sources"], [dict(record, status="structured_observation")])
        run["records"] = [dict(record_id="catalog:row", read_scope="metadata", url="https://example.org/row",
                               description="Unrelated metadata " * 4000)]
        brief = brief_report(run)
        self.assertIn("handoff", brief["sources"][0])
        self.assertNotIn("description", brief["sources"][0])
        self.assertEqual(brief["sources"][0]["url"], run["records"][0]["url"])

    def test_failed_lookup_keeps_doi_and_specific_source_failure(self):
        with patch.object(sources, "resolve", return_value=[]):
            run = Engine().verify_claim("The diameter was 42 μas.", FIRST)
        run["coverage"].append(dict(provider="crossref", operation="resolve", status="source_error", reason="timeout"))
        brief = brief_report(run)
        self.assertEqual(brief["findings"], [])
        self.assertEqual(brief["sources"], [{"doi": FIRST, "publisher_url": "https://doi.org/" + FIRST,
                                             "status": "unresolved_identifier"}])
        self.assertIn("crossref resolve: timeout.", brief["gaps"])

    def test_mismatched_record_cannot_supply_another_claim_or_conceal_a_notice(self):
        run = run_with_passage()
        rid = run["claims"][0]["record_id"]
        run["records"] = [dict(record_id=rid, integrity="corrected", relations=[
            {"direction": "updated-by", "id": SECOND}])]
        run["answer_context"] = answer_context(run)
        run["evidence"][0]["record_id"] = "doi:" + FIRST
        brief = brief_report(run)
        self.assertFalse(brief["findings"])
        self.assertIn(rid, " ".join(brief["gaps"]))
        self.assertEqual(brief["sources"][0]["editorial_notices"], ["https://doi.org/" + SECOND])

    def test_ambiguous_title_keeps_the_candidates_needed_for_the_question(self):
        run = dict(operation="research", status="needs_clarification", clarification="Which DOI?",
                   records=[dict(title="A study", doi=doi, url="https://doi.org/" + doi) for doi in (FIRST, SECOND)])
        brief = brief_report(run)
        self.assertEqual(brief["clarification"], "Which DOI?")
        self.assertEqual(brief["findings"], [])
        self.assertEqual([(row["doi"], row["status"]) for row in brief["sources"]],
                         [(FIRST, "candidate"), (SECOND, "candidate")])


@skipUnless(find_spec("mcp"), "Install .[mcp] to test MCP")
class BriefMCPTests(IsolatedAsyncioTestCase):
    async def test_flag_through_sdk_no_call_for_unsupported_operation_and_no_private_echo(self):
        from mcp.shared.memory import create_connected_server_and_client_session
        from sprut_search.mcp import create_server
        from sprut_search.mcp_client import dispatch
        async with create_connected_server_and_client_session(create_server(Engine())) as client:
            count = 0
            call = client.call_tool

            async def counted(*a, **kw):
                nonlocal count
                count += 1
                return await call(*a, **kw)

            with patch.object(client, "call_tool", side_effect=counted), patch.object(sources, "resolve") as network:
                async def brief(*args):
                    return await dispatch(client, "", ["--brief", *args], "sprut-search-call")
                for args in ((), ("catalog", "{}"), ("research", "[]")):
                    self.assertEqual((await brief(*args))[0], 1)
                self.assertEqual(count, 0)
                code, private = await brief("verify_claim", json.dumps({"claim": "Contact a@b.test", "doi": FIRST}))
                self.assertEqual((code, private["status"]), (0, "needs_clarification"))
                self.assertNotIn("a@b.test", json.dumps(private))
                self.assertTrue(private["clarification"])
                code, offline = await brief("research", json.dumps({"question": QUESTION, "profile": "offline"}))
                self.assertEqual((code, offline["profile"], offline["http_requests"]), (0, "offline", 0))
                self.assertEqual(offline["findings"], [])
                self.assertEqual([s["doi"] for s in offline["sources"]], [FIRST, SECOND])
                self.assertEqual(count, 2)
                network.assert_not_called()
