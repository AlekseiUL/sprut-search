"""Public DOI passage reader: exact identity, author attribution and version-specific rights."""

from unittest import TestCase, mock

from sprut_search import sources
from sprut_search.source_http import SourceError


DOI = "10.1234/orchard"
BASE = "https://api.crossref.org/works/"
GRANT = {"content-version": "vor", "URL": "http://creativecommons.org/licenses/by/4.0",
         "start": {"date-time": "2019-07-01T00:00:00Z"}}
SENTENCE = "The measured leaf area was 20 cm<jats:sup>2</jats:sup>."


def deposit(**fields):
    return {"type": "journal-article", "DOI": DOI, "title": ["An orchard experiment"],
            "author": [{"given": "June", "family": "Orchard"}], "license": [GRANT],
            "abstract": "<jats:title>Abstract</jats:title><jats:p>" + SENTENCE + "</jats:p>", **fields}


class OpenArticleTests(TestCase):
    def test_qualified_or_attributed_results_never_become_standalone_findings(self):
        from sprut_search.claim_check import assess
        from sprut_search.interpret import plan, select_evidence
        claim = "The mean fruit mass was 18 g."
        question = plan("What is the mean fruit mass?")
        for lead, ending in [
            ("", "However, this was a preliminary estimate that did not hold in the final analysis."),
            ("A previous survey reported the following result. ", ""),
            ("Background. ", "In our trial this comparison was inconclusive."),
        ]:
            for filler in ("", "We describe the orchard sampling areas in the article. " * 15):
                with self.subTest(lead=lead, ending=ending, long=bool(filler)):
                    item = deposit(abstract=lead + filler + claim + " " + ending)
                    record = sources._crossref(item)
                    passages = self.read(item)
                    self.assertEqual(assess(claim, record, passages)["verdict"], "insufficient")
                    self.assertIsNone(select_evidence(question, record, passages))

    def read(self, item):
        with mock.patch.object(sources, "fetch_json", return_value={"message": item}) as fetch:
            passages = sources.read_open_article(DOI)
            fetch.assert_called_once_with("crossref", BASE + DOI)
            return passages

    def test_publisher_deposit_exposes_only_licensed_abstract_with_exact_locator(self):
        item = deposit(license=[{**GRANT, "content-version": "tdm", "URL": "https://example.org/tdm"}, GRANT])
        self.assertTrue(sources._crossref(item)["licensed_abstract_available"])
        snippet, = self.read(item)
        self.assertEqual(snippet["text"], "The measured leaf area was 20 cm^(2).")
        self.assertEqual(snippet["read_scope"], "abstract_passage")
        self.assertEqual(snippet["locator"], "abstract/p[1]")
        self.assertEqual(snippet["url"], "https://doi.org/" + DOI)
        self.assertEqual(snippet["source_url"], BASE + DOI)
        self.assertEqual(snippet["attribution"], "June Orchard · An orchard experiment")
        self.assertEqual(snippet["license_url"], "https://creativecommons.org/licenses/by/4.0/")
        self.assertEqual(snippet["context"], [])

    def test_abstract_context_is_bound_to_the_same_structured_paragraph(self):
        settings = "Measurements were collected in mature trees before sunrise. " * 12
        result = "The measured leaf area was 20 square centimetres."
        item = deposit(abstract="<jats:abstract><jats:sec><jats:title>Findings</jats:title>"
                       "<jats:p>Another population was observed in autumn.</jats:p><jats:p>"
                       + settings + result + "</jats:p></jats:sec></jats:abstract>")
        snippets = self.read(item)
        matched = next(p for p in snippets if p["text"] == result)
        self.assertEqual(matched["locator"], "abstract/sec[1]/p[2]/sentence[13]")
        self.assertEqual(matched["section"], "Abstract / Findings")
        self.assertEqual(matched["context"], [{"text": settings + result, "locator": "abstract/sec[1]/p[2]"}])

    def test_background_stays_identifiable_to_the_claim_checker(self):
        xml = ("<jats:title>Background</jats:title><jats:p>Earlier work measured average heights.</jats:p>"
               "<jats:title>Results</jats:title><jats:p>Mean height in our study was 12 cm.</jats:p>")
        self.assertEqual([p["section"] for p in self.read(deposit(abstract=xml))],
                         ["Abstract / Background", "Abstract / Results"])

    def test_ambiguous_rights_and_embargo_never_release_text(self):
        for changes in ([], [{**GRANT, "content-version": "am"}], [{**GRANT, "content-version": "tdm"}],
                        [{**GRANT, "content-version": "unspecified"}], [GRANT, {**GRANT, "URL": "restricted"}],
                        [{**GRANT, "URL": "https://creativecommons.org/licenses/by-nc/4.0/"}],
                        [{**GRANT, "start": {"date-time": "2999-01-01T00:00:00Z"}}],
                        [{**GRANT, "start": {}}]):
            with self.subTest(changes=changes):
                item = deposit(license=changes)
                self.assertNotIn("licensed_abstract_available", sources._crossref(item))
                with self.assertRaisesRegex(SourceError, "crossref: rights_unknown"):
                    self.read(item)

    def test_wrong_grantee_work_type_identity_and_corrections(self):
        with self.assertRaisesRegex(SourceError, "identity_mismatch"):
            self.read(deposit(DOI=DOI + "erratum"))
        with self.assertRaisesRegex(SourceError, "editorial_notice"):
            self.read(deposit(**{"updated-by": [{"type": "correction", "DOI": DOI + ".1"}]}))
        with self.assertRaisesRegex(SourceError, "attribution_unavailable"):
            self.read(deposit(author=[]))
        with self.assertRaisesRegex(SourceError, "attribution_unavailable"):
            self.read(deposit(title=[]))
        self.assertEqual(self.read(deposit(type="posted-content")), [])
        with mock.patch.object(sources, "fetch_json") as fetch:
            self.assertIsNone(sources.open_article_provider("https://example.org/arbitrary"))
            with self.assertRaises(ValueError):
                sources.read_open_article("https://example.org/arbitrary")
            fetch.assert_not_called()

    def test_foreign_material_and_unsupported_markup_omitted(self):
        for abstract in ('<!DOCTYPE x><jats:p>Untrusted paragraph.</jats:p>',
                         '<jats:p>Study licensed under <license>reprint only</license>.</jats:p>',
                         '<jats:p>© Third Party Foundation.</jats:p>',
                         '<jats:p>&#169; Third Party Foundation.</jats:p>',
                         '<jats:p>Table value: <inline-formula>2^3</inline-formula>.</jats:p>',
                         '<jats:p>Located paragraph.</jats:p> Omitted qualification.',
                         '<p xmlns="https://example.org/foreign">Unrelated account.</p>'):
            with self.subTest(abstract=abstract):
                self.assertEqual(self.read(deposit(abstract=abstract)), [])
