"""A general question can yield a useful reading lead without certifying the whole answer."""
import unittest
from unittest.mock import patch

from sprut_search import claim_check, sources
from sprut_search.brief import _review_lead
from sprut_search.engine import Engine


DOI = "10.1234/fictional"
ROW = dict(provider="crossref", title="Reflective pavement and heat mitigation", doi=DOI,
           authors=["A. Example"], kind="publication", source_url="https://example.org/article",
           licensed_abstract_available=True)
STATEMENT = "Mean radiant temperature over reflective pavement was 2 °C higher during midday."
PASSAGE = dict(text=STATEMENT, locator="abstract/p[1]/sentence[2]", section="Abstract", doi=DOI,
               url="https://doi.org/" + DOI, license="CC BY 4.0", read_scope="abstract_passage",
               license_url="https://creativecommons.org/licenses/by/4.0/", attribution="A. Example",
               context=[dict(text="Pedestrian measurements were made in summer. " + STATEMENT,
                             locator="abstract/p[1]")])


class ReviewWorkflow(unittest.TestCase):
    def test_review_lead_keeps_a_scoped_interval_without_certifying_a_paraphrase(self):
        claim = ("For shoreline monitoring in 2019, the researchers estimated that runoff carried "
                 "between 1.1–4.9 million kilograms of sediment into protected western coastal waters.")
        passage = dict(PASSAGE, section="Results", context=[], text=(
            "Sediment exports over 2019 totalled 1.1–4.9 million tonnes."))
        alternatives = [
            dict(passage, locator="other", text="Coal exports over 2019 totalled 1.1–4.9 million tonnes."),
            dict(passage, locator="older", text=passage["text"].replace("2019", "1994")),
        ]
        checked = claim_check.assess(claim, ROW, [*alternatives, passage])
        self.assertEqual(checked["verdict"], "insufficient")
        self.assertFalse(checked["evidence"])
        lead, = checked["review_passages"]
        self.assertEqual(lead["locator"], passage["locator"])
        comparison = _review_lead(lead)["quantity_comparison"]
        self.assertEqual((comparison["scope"], comparison["comparison"]), ("quantity_only", "different_value"))
        self.assertEqual(comparison["reported"]["lower"]["unit"], "million tonnes")
        self.assertEqual(comparison["draft"]["upper"]["unit"], "million kilograms")
        converted = claim_check.assess(claim.replace("million kilograms", "billion kilograms"), ROW, [passage])
        self.assertEqual(converted["verdict"], "insufficient")
        self.assertEqual(converted["review_passages"][0]["quantity_comparison"]["comparison"], "equivalent")

    def test_open_question_lead_and_subsequent_exact_check(self):
        def index(provider, identifier):
            return [ROW] if provider == "crossref" else []

        with patch.object(sources, "search", return_value=[]), patch.object(sources, "resolve", side_effect=index), \
                patch.object(sources, "search_journal_titles", return_value=[ROW]), \
                patch.object(sources, "pmc_id", return_value=[]), \
                patch.object(sources, "read_open_article", return_value=[PASSAGE]):
            engine = Engine()
            question = "Как прохладные дорожные покрытия влияют на тепловую нагрузку пешеходов летом?"
            run = engine.research(question)
            self.assertEqual(run["status"], "partial")
            self.assertFalse(run["claims"] or run["evidence"])
            self.assertEqual(run["records"][0]["read_scope"], "abstract_passage")
            lead, = run["review_passages"]
            self.assertEqual((lead["doi"], lead["locator"], lead["read_scope"]),
                             (DOI, PASSAGE["locator"], "abstract_passage"))
            for text, verdict in [(STATEMENT, "supports"), (STATEMENT.replace("higher", "lower"), "contradicts")]:
                checked = engine.verify_claim(text, DOI, locator=lead["locator"])
                self.assertEqual((checked["verdict"], checked["evidence"][0]["locator"]), (verdict, lead["locator"]))
                self.assertEqual(checked["records"][0]["read_scope"], "abstract_passage")
                self.assertNotEqual(checked["records"][0]["access"], "open")
            self.assertEqual(engine.verify_claim(STATEMENT, DOI, locator="absent")["reason"], "locator_unavailable")

    def test_editorial_or_identity_problem_blocks_secondary_readers(self):
        def index(provider, identifier):
            return [dict(ROW, pmcid="PMC8123")] if provider == "crossref" else []

        with patch.object(sources, "resolve", side_effect=index), patch.object(sources, "read_open_article") as secondary:
            for reason in ("editorial_notice", "identity_mismatch"):
                with patch.object(sources, "read_passages", side_effect=sources.SourceError("europe_pmc", reason)):
                    checked = Engine().verify_claim(STATEMENT, DOI)
                    self.assertEqual((checked["verdict"], checked["reason"]), ("insufficient", reason))
                    self.assertFalse(checked["evidence"] or checked.get("review_passages"))
            secondary.assert_not_called()
