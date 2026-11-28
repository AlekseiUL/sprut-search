import unittest
from unittest.mock import patch

from sprut_search import sources
from sprut_search.engine import Engine
from sprut_search.interpret import plan
from test_open_article import deposit


class PublicationComparison(unittest.TestCase):
    def test_only_years_attached_to_publications_are_removed_from_proof_terms(self):
        for question in ("Compare the 2017 paper with the 2020 article on rain measured in 2017 and 2018.",
                         "Сопоставь публикацию 2017 года и статью 2020 года о дожде, измеренном в 2017 и 2018."):
            p = plan(question)
            self.assertEqual(p["compared_publication_years"], [2017, 2020])
            self.assertTrue({"2017", "2018"} <= set(p["evidence_terms"]))
            self.assertNotIn("2020", p["evidence_terms"])
        hint = "2017 paper and 2020 article on rain measured in 2017 and 2018"
        self.assertNotIn("2020", plan(question, hint)["query_terms"])

    def test_missing_findings_are_distinct_from_missing_metadata(self):
        q = "Compare the 2017 paper with the 2020 article on ring diameter."
        def titles(query, limit, year=None):
            raw = deposit(DOI=f"10.1234/ring{year}", title=["Ring diameter measurements"],
                          published={"date-parts": [[year]]},
                          abstract="<p>The ring diameter increased by 8 μas in our sample.</p>")
            if year == 2020:
                raw["license"] = []
            return [sources._crossref(raw)]
        with patch.object(sources, "search_journal_titles", side_effect=titles), patch.object(
                sources, "search", return_value=[]), patch.object(sources, "resolve", return_value=[]):
            engine = Engine()
            r = engine.research(q)
            bib = engine.search(q)
        self.assertEqual([rec["year"] for rec in r["records"]], [2017, 2020])
        self.assertEqual((r["status"], r["answer_context"]["result"]), ("partial", "incomplete_comparison"))
        self.assertEqual(r["answer_context"]["missing_evidence_years"], [2020])
        self.assertEqual([claim["record_id"] for claim in r["claims"]], ["doi:10.1234/ring2017"])
        self.assertEqual(bib["status"], "ok")
        self.assertNotIn("missing_evidence_years", bib)

    def test_dates_are_bound_to_publications(self):
        cases = {
            "Сопоставь публикацию 2022 года и статью 2025 года о размере выборки": [2022, 2025],
            "Compare the 2017 paper with the 2020 article on optical surveys": [2017, 2020],
            "Contrast the paper published in 2020 with the article published in 2012": [2020, 2012],
            "Compare summer measurements in 2016 and 2020 from the 2022 article": [],
            "Compare papers published between 2010 and 2015 on wind speeds": [],
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                p = plan(question)
                self.assertEqual(p["compared_publication_years"], expected)
                if expected:
                    self.assertEqual((p["year_from"], p["year_to"]), (None, None))

    def test_crossref_limits_the_title_query_to_the_requested_year(self):
        with patch.object(sources, "_request_rows", return_value=[]) as fetch:
            sources.search_journal_titles("coastal sediment", 8, year=2004)
        self.assertEqual(fetch.call_args.args[2], {"query.title": "coastal sediment", "rows": 8,
                         "filter": "type:journal-article,from-pub-date:2004-01-01,until-pub-date:2004-12-31"})

    def test_two_years_remain_visible_and_a_missing_year_is_reported(self):
        def record(year, slug):
            return {"year": year, "title": "Coastal sediment measurements", "kind": "publication",
                    "doi": "10.9999/" + slug, "provider": "crossref", "url": "https://example.org/" + slug}
        old, left, right = record(1990, "old"), record(2017, "left"), record(2020, "right")
        extra = record(2017, "extra")
        question = "Compare the 2017 paper with the 2020 article on coastal sediment measurements"
        for second in ([right], []):
            with self.subTest(second=bool(second)):
                with patch.object(sources, "search_journal_titles", side_effect=[[left, extra], second]) as crossref, \
                     patch.object(sources, "search", return_value=[old]):
                    report = Engine().search(question, query_en="coastal sediment measurements", limit=2)
                self.assertEqual([call.kwargs["year"] for call in crossref.call_args_list], [2017, 2020])
                self.assertEqual({r["year"] for r in report["records"]}, {2017, 2020} if second else {2017})
                if not second:
                    self.assertEqual(report["status"], "partial")
                    self.assertTrue(any("2020" in gap for gap in report["gaps"]))
