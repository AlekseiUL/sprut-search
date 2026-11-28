import unittest
from unittest.mock import patch

from sprut_search import sources
from sprut_search.engine import Engine
from sprut_search.interpret import plan


class PublicationComparison(unittest.TestCase):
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
