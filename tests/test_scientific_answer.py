"""Check the evidence a reader or agent may carry into a scientific answer."""
from unittest import TestCase
from unittest.mock import patch

from sprut_search import sources
from sprut_search.engine import Engine
from sprut_search.report import answer_context, markdown
from test_article_tables import DOI, TABLE, article, resolve_doi


def run_with_passage():
    rid = "doi:10.1038/sdata.2016.18"
    passage = dict(record_id=rid, evidence_id="e1", text="F1. (meta)data are assigned a globally unique and persistent identifier",
                   section="The FAIR Guiding Principles", locator="boxed-text#bx2/p[2]",
                   read_scope="fulltext_passage", url="https://europepmc.org/articles/PMC4792175#bx2",
                   attribution="Wilkinson et al.", license="CC BY 4.0",
                   license_url="https://creativecommons.org/licenses/by/4.0/")
    claim = dict(claim_id="c1", record_id=rid, text="F1 requires a globally unique and persistent identifier.",
                 kind="paraphrase", evidence_ids=["e1"])
    return dict(operation="research", question="What does F1 mean?", status="ok", plan={"language": "en"},
                evidence=[passage], claims=[claim], records=[], coverage=[], gaps=[])


class ScientificAnswerTests(TestCase):
    def test_paraphrase_can_be_checked_against_the_authors_words(self):
        run = run_with_passage()
        text = markdown(run)
        for field in ("text", "url", "attribution", "license", "license_url"):
            self.assertIn(run["evidence"][0][field], text)
        self.assertLess(text.index(run["claims"][0]["text"]), text.index(run["evidence"][0]["text"]))
        self.assertIn("boxed-text#bx2/p", text)
        self.assertEqual(answer_context(run)["findings"][0]["evidence_ids"], ["e1"])

    def test_abstract_scope_and_no_cross_article_claims(self):
        run = run_with_passage()
        run["evidence"][0]["read_scope"] = "abstract_passage"
        self.assertEqual(answer_context(run)["evidence_scopes"], {"e1": "abstract_passage"})
        self.assertIn("authors’ abstract", markdown(run))
        run["evidence"][0]["record_id"] = "doi:10.1234/different"
        self.assertFalse(answer_context(run)["findings"])
        self.assertNotIn("F1 requires", markdown(run))

    def test_table_renders_result_with_axes_footnote_and_citation_before_source_list(self):
        with patch.object(sources, "resolve", side_effect=resolve_doi), patch.object(sources, "fetch", return_value=article(body=TABLE)):
            run = Engine().read_table(DOI, row="Summer / North", column="Maximum / Δ°C (95% CI)", table="Table 4")
        text = markdown(run)
        for field in ("row", "column", "value", "label", "caption", "note"):
            self.assertIn(run["cell"][field], text)
        self.assertIn("Season / Site", text)
        self.assertIn("/cell", text)
        self.assertNotIn("Maximum / p", text)
        self.assertEqual(answer_context(run)["result"], "reported_cell")
        self.assertEqual(list(answer_context(run)["evidence_scopes"].values()), ["table_cell"])

    def test_manual_candidates_remain_outside_the_evidence_index(self):
        run = run_with_passage()
        passage = run["evidence"].pop()
        run.update(operation="verify_claim", status="partial", verdict="insufficient", reason="no_matching_statement",
                   claims=[], review_passages=[passage])
        context = answer_context(run)
        self.assertEqual((context["result"], context["findings"], context["evidence_scopes"]), ("unresolved", [], {}))
        self.assertIn("Finish the answer", context["next_check"])
        self.assertIn("more precise SPRUT locator", context["next_check"])
        text = markdown(run)
        self.assertLess(text.index("insufficient"), text.index("For manual comparison"))
        self.assertLess(text.index(passage["url"]), text.index("Next check"))

    def test_inaccessible_text_and_repeated_check_keep_the_original_gap(self):
        run = run_with_passage()
        run.update(operation="verify_claim", status="partial", claims=[], evidence=[], verdict="insufficient",
                   reason="licensed_text_unavailable", gaps=["No eligible article text was available."])
        first = answer_context(run)
        self.assertIn("independently checked primary sources", first["next_check"])
        self.assertNotIn("locator", first["next_check"])
        self.assertNotIn("0 new network requests", markdown(run))
        run.update(retry={"suppressed": True, "scope": "source_access"}, http_requests=0)
        self.assertEqual(answer_context(run), first)
        text = markdown(run)
        self.assertIn("insufficient", text)
        self.assertIn("0 new network requests", text)
        self.assertIn(run["gaps"][0], text)
        run.update(profile="offline", plan={"language": "ru"})
        self.assertIn("локальной копии", answer_context(run)["next_check"])

    def test_abstract_reading_leads_preserve_manual_status_and_parent_context_once(self):
        run = run_with_passage()
        source = run["evidence"].pop()
        source.update(doi="10.1038/sdata.2016.18", read_scope="abstract_passage",
                      context=[{"text": "Context giving the population and study conditions.", "locator": "abstract/p[1]"}])
        run.update(status="partial", claims=[], review_passages=[source, dict(source, text="Second sentence.")])
        context = answer_context(run)
        self.assertEqual((context["result"], context["findings"]), ("passages_for_review", []))
        text = markdown(run)
        self.assertEqual(text.count("Context giving"), 1)
        self.assertIn("authors’ abstract", text)
        self.assertIn("https://doi.org/10.1038/sdata.2016.18", text)
        self.assertIn("remains unresolved", text)

    def test_metadata_only_points_to_missing_result_and_offline_stays_local(self):
        run = run_with_passage()
        rec = dict(title="Reflective pavements in summer", url="https://doi.org/10.1234/pavement",
                   record_id="doi:10.1234/pavement", read_scope="metadata", kind="publication", origins=[])
        run.update(status="partial", question="How did reflective pavement affect pedestrians’ mean radiant temperature in summer?",
                   claims=[], evidence=[], records=[rec], gaps=["No licensed results passage was available."])
        self.assertEqual(answer_context(run)["result"], "bibliography_only")
        text = markdown(run)
        self.assertIn(rec["url"], text)
        self.assertEqual(text.count(run["gaps"][0]), 1)
        self.assertIn("table row", text)
        self.assertLess(text.index(run["gaps"][0]), text.index(rec["title"]))
        run["profile"] = "offline"
        self.assertIn("local copy", answer_context(run)["next_check"])

    def test_contradictory_evidence_is_distinct_from_support(self):
        run = run_with_passage()
        run.update(operation="verify_claim", verdict="contradicts", claims=[])
        self.assertEqual(answer_context(run)["result"], "contradicts")
        self.assertIn("contradicts", markdown(run))
        self.assertIn(run["evidence"][0]["url"], markdown(run))
