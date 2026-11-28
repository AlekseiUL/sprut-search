"""An ordinary comparison can name both author groups without using the word 'original'."""
import unittest
from unittest.mock import patch

from sprut_search.engine import Engine
from sprut_search.research_routes import replication_plan


class DatedComparison(unittest.TestCase):
    question = ("Сопоставь работу Иванов, Петров и Волков (2011) с концептуальной репликацией "
                "Meyer, Green и Miller (2018). Что показали участники?")
    original = "10.1234/original"
    replication = "10.1234/repeat"

    def test_years_and_named_groups_survive_language_punctuation_and_role_order(self):
        english = ("How do the 2011 study by Ivanov, Petrov, and Volkov and the 2018 conceptual "
                   "replication by Meyer, Green, and Miller compare?")
        reversed_roles = ("Compare the direct replication by Meyer & Miller (2018) with the study "
                          "by Ivanov and Petrov (2011).")
        for text, authors, replication_authors, kind in (
                (self.question, ["Иванов", "Петров", "Волков"], ["Meyer", "Green", "Miller"], "conceptual"),
                (english, ["Ivanov", "Petrov", "Volkov"], ["Meyer", "Green", "Miller"], "conceptual"),
                (reversed_roles, ["Ivanov", "Petrov"], ["Meyer", "Miller"], "direct")):
            with self.subTest(question=text):
                pair = replication_plan(text)
                self.assertEqual((pair["original"]["authors"], pair["original"]["year"]), (authors, 2011))
                replica = pair["replication"]
                self.assertEqual((replica["authors"], replica["year"], replica["requested_type"]),
                                 (replication_authors, 2018, kind))

    def test_two_named_citations_do_not_turn_comments_into_a_comparison(self):
        for question in ("What did the 2014 study by Walker say about database replication?",
                         "What did the study by Walker (2014) find? Was there money for a replication?",
                         "Compare the work of two teaching groups and budgets for replication.",
                         "Compare the study by Brown (2002) with data replication by Green (2017).",
                         "The study by Lee (2002) covers a proposal to fund a replication by Gray (2019)."):
            with self.subTest(question=question):
                self.assertIsNone(replication_plan(question))

    def test_only_matching_families_years_and_kind_are_retained(self):
        def item(doi, families, year, title):
            return {"DOI": doi, "title": [title], "type": "journal-article",
                    "author": [{"family": surname} for surname in families],
                    "published": {"date-parts": [[year]]}}

        valid_original = item(self.original, ["Ivanov", "Petrov", "Volkov"], 2011, "Students and retention")
        valid_replica = item(self.replication, ["Meyer", "Green", "Miller"], 2018, "A conceptual replication")
        given = item("10.1234/given", ["Ivanov", "Petrov", "White"], 2011, "Another experiment")
        given["author"][-1]["given"] = "Volkov"
        wrong_year = item("10.1234/late", ["Ivanov", "Petrov", "Volkov"], 2020, "A later commentary")
        wrong_method = item("10.1234/direct", ["Meyer", "Green", "Miller"], 2018, "A direct replication")
        wrong_authors = item("10.1234/neighbor", ["Meyer", "Brown", "Miller"], 2018, "A conceptual replication")
        rows = [valid_original, valid_replica, given, wrong_year, wrong_method, wrong_authors]
        with patch("sprut_search.sources.fetch_json", return_value={"message": {"items": rows}}):
            report = Engine().research(self.question)
        self.assertEqual(report["study_pair"], {"original": "doi:" + self.original,
                                                "replication": "doi:" + self.replication})
        self.assertEqual(report["status"], "partial")
        self.assertFalse(report["claims"])
        self.assertTrue(any("методам" in s for s in report["gaps"]))
        self.assertEqual({h["publisher_url"] for h in report["answer_context"]["primary_sources"]},
                         {"https://doi.org/" + self.original, "https://doi.org/" + self.replication})

    def test_underdetermined_named_role_is_left_open(self):
        spec = {"type": "journal-article", "title": ["A conceptual replication"],
                "published": {"date-parts": [[2018]]}, "author": [{"family": x} for x in ("Meyer", "Green", "Miller")]}
        raw = {"message": {"items": [{**spec, "DOI": "10.1234/first"}, {**spec, "DOI": "10.1234/second"}]}}
        with patch("sprut_search.sources.fetch_json", return_value=raw):
            result = Engine().research(self.question)
        self.assertEqual(result["status"], "needs_clarification")
        self.assertNotIn("replication", result["study_pair"])
        self.assertFalse(result["claims"])

    def test_three_named_authors_counterchecked_with_citation(self):
        original = {"DOI": self.original, "title": ["Learning conditions"], "type": "journal-article",
                    "published": {"date-parts": [[2011]]}, "author": [{"family": x} for x in ("Ivanov", "Petrov", "Volkov")]}
        replica = {"DOI": self.replication, "title": ["A conceptual replication of Ivanov, Petrov, and Volkov (2011)"],
                   "type": "journal-article", "published": {"date-parts": [[2018]]},
                   "author": [{"family": x} for x in ("Meyer", "Green", "Miller")], "reference": [{"DOI": self.original}]}
        with patch("sprut_search.sources.fetch_json", return_value={"message": {"items": [original, replica]}}):
            result = Engine().research(self.question)
        self.assertEqual(result["study_pair"]["relationship"], "replication_title_and_cited_doi")
        self.assertFalse(result["claims"])
