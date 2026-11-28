"""Verify the path from a named publication to a licensed passage or a manual reading link."""
import unittest
from unittest.mock import patch

from sprut_search import sources
from sprut_search.engine import Engine
from sprut_search.report import answer_context, markdown
from sprut_search.source_open_article import run_deposit, use_run_deposits
from test_open_article import DOI, GRANT, deposit
from test_jats_pilot import parse


TITLE = "Ring observations of the southern sky"
QUESTION = f'What ring diameter was reported in the paper “{TITLE}”?'
JATS = ('<jats:p>We measured a ring diameter of 42 ± 3\n'
        '<jats:italic>μ</jats:italic>\n  as. A model used M<jats:sub>⊙</jats:sub>.</jats:p>')


class PassageRouteTests(unittest.TestCase):
    def test_read_the_named_paper_from_the_current_deposit(self):
        inputs = []
        def titles(title, limit):
            inputs.append(title)
            return [sources._crossref(deposit(DOI="10.1234/neighbor", title=[TITLE + " II"], abstract=JATS)),
                    sources._crossref(deposit(title=[TITLE], abstract=JATS))]
        with patch.object(sources, "search_journal_titles", side_effect=titles), patch.object(
                sources, "search", return_value=[]), patch.object(sources, "resolve", return_value=[]), patch.object(
                sources, "read_open_article", side_effect=AssertionError("needless second Crossref request")):
            result = Engine().research(QUESTION)
        self.assertEqual(inputs, [TITLE])
        self.assertEqual([rec["doi"] for rec in result["records"]], [DOI])
        passage, = result["evidence"]
        self.assertEqual(passage["text"], "We measured a ring diameter of 42 ± 3 μas. A model used M_(⊙).")
        self.assertEqual((passage["locator"], passage["license"]), ("abstract/p[1]", "CC BY 4.0"))
        self.assertEqual(result["coverage"][-1]["retrieval"], "same_run_deposit")
        self.assertIsNone(run_deposit(DOI))

    def test_source_scope_and_duplicate_grants(self):
        with use_run_deposits():
            sources._crossref(deposit())
            self.assertTrue(run_deposit(DOI))
            sources._crossref(deposit(license=[dict(GRANT, URL="https://creativecommons.org/licenses/by-nc/4.0/")]))
            self.assertIsNone(run_deposit(DOI))
        with use_run_deposits():
            sources._crossref(deposit(license=[]))
            self.assertIsNone(run_deposit(DOI))
        with patch.object(sources, "search_journal_titles") as fetch:
            result = Engine("offline").research(QUESTION)
            self.assertEqual(result["http_requests"], 0)
            self.assertNotIn("primary_sources", result["answer_context"])
            fetch.assert_not_called()

    def test_duplicate_titles_ask_for_an_identifier(self):
        with patch.object(sources, "search_journal_titles", return_value=[
                sources._crossref(deposit(title=[TITLE])),
                sources._crossref(deposit(DOI="10.1234/different", title=[TITLE]))]), patch.object(
                sources, "search", return_value=[]), patch.object(sources, "read_open_article") as read:
            result = Engine().research(QUESTION)
        self.assertEqual(result["status"], "needs_clarification")
        self.assertEqual(len(result["records"]), 2)
        self.assertEqual(result["evidence"], [])
        read.assert_not_called()

    def test_indices_are_literal_and_prefix_join_requires_number_and_monosymbol(self):
        text = ('<p>Capacities of M<sub>⊕</sub> and M<sub>⊙</sub> were compared. '
                'We used <italic>μ</italic>\n as a variable; also 42 <italic>μ</italic> as written.</p>')
        self.assertEqual(parse(text)[0]["text"], "Capacities of M_(⊕) and M_(⊙) were compared. "
                         "We used μ as a variable; also 42 μ as written.")
        self.assertEqual(parse('<p>We used 2 <italic>μ</italic>\n as a reference value.</p>')[0]["text"],
                         "We used 2 μ as a reference value.")
        self.assertEqual(parse('<p>The compound index is M<sub>⊙/2</sub>.</p>'), [])

    def test_per_record_reading_links_report_rights_without_releasing_text(self):
        denied = "10.1234/no-grant"
        record = {"doi": denied, "record_id": "doi:" + denied, "pmcid": "PMC123", "title": TITLE,
                  "kind": "publication", "origins": [], "url": None, "read_scope": "metadata"}
        run = {"status": "partial", "profile": "free-only", "question": QUESTION, "operation": "research",
               "records": [record], "coverage": [{"provider": "europe_pmc", "operation": "read_passages",
               "status": "source_error", "reason": "rights_unknown", "n_received": 0, "record_id": record["record_id"]}],
               "plan": {"language": "en"}, "claims": [], "evidence": [], "gaps": [], "checked_at": "today"}
        source, = answer_context(run)["primary_sources"]
        self.assertEqual((source["reason"], source["publisher_url"], source["archive_url"]), ("rights_unknown",
            "https://doi.org/" + denied, "https://pmc.ncbi.nlm.nih.gov/articles/PMC123/"))
        rendered = markdown(run)
        self.assertIn(source["publisher_url"], rendered)
        self.assertIn(source["archive_url"], rendered)
        # A located result for a different publication cannot hide this reading gap.
        run["review_passages"] = [{"record_id": "doi:10.1234/another"}]
        run["available_tables"] = [{"doi": "10.1234/another", "label": "Table 1"}]
        self.assertEqual(answer_context(run)["primary_sources"], [source])


if __name__ == "__main__":
    unittest.main()
