"""Synthetic education records exercise a source that uses its own accession numbers."""

import unittest
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from sprut_search import source_special, sources
from sprut_search.source_http import SourceError


class EducationSourceTests(unittest.TestCase):
    @patch.object(source_special, "fetch_json")
    def test_field_projection_and_source_link(self, get):
        get.return_value = {"response": {"docs": [
            {"id": "EJ1234567", "title": "Teachers&apos; observations", "author": ["Orchard, Jo"],
             "publicationdateyear": 2020, "description": "RESTRICTED_ABSTRACT",
             "url": "https://doi.org/10.1234/OBS", "publicationtype": ["Journal Articles"]},
            {"id": "ED112233", "title": "Class sizes", "url": "https://private.example/SECRET_QUERY",
             "fulltext": "RESTRICTED_FILE"},
        ]}}
        rows = sources.search("eric", "class size", 2)
        query = parse_qs(urlsplit(get.call_args.args[1]).query)
        self.assertEqual(query["rows"], ["2"])
        self.assertNotIn("description", query["fields"][0])
        self.assertEqual(rows[0]["doi"], "10.1234/obs")
        self.assertEqual(rows[0]["title"], "Teachers' observations")
        self.assertEqual(rows[0]["source_url"], "https://eric.ed.gov/?id=EJ1234567")
        self.assertEqual(rows[1]["url"], "https://eric.ed.gov/?id=ED112233")
        self.assertNotIn("RESTRICTED", repr(rows))
        self.assertNotIn("SECRET_QUERY", repr(rows))

    @patch.object(source_special, "fetch_json")
    def test_exact_accession_requires_id_match(self, get):
        get.return_value = {"response": {"docs": [{"id": "ED123456", "title": "Orchard class sizes"}]}}
        row, = sources.resolve("eric", "ed123456")
        query = parse_qs(urlsplit(get.call_args.args[1]).query)
        self.assertEqual(query["search"], ["id:ED123456"])
        self.assertEqual(row["eric"], "ED123456")
        self.assertEqual(sources.resolve("eric", "ED654321"), [])
        self.assertEqual(sources.resolve("eric", "PMID:12345"), [])

    @patch.object(source_special, "fetch_json")
    def test_unknown_or_invalid_response(self, get):
        get.return_value = {"response": {"docs": []}}
        self.assertEqual(sources.search("eric", "class size"), [])
        get.return_value = {"error": "a private query fragment"}
        with self.assertRaisesRegex(SourceError, "^eric: invalid_response$"):
            sources.search("eric", "class size")

    @patch.object(sources, "fetch_json")
    def test_foundational_query_cites_and_exact_title(self, get):
        get.return_value = {"resultList": {"result": []}}
        sources.search("europe_pmc", "FAIR guiding principles", foundational=True)
        query = parse_qs(urlsplit(get.call_args.args[1]).query)
        self.assertEqual(query["query"], ['TITLE:"FAIR guiding principles"'])
        self.assertEqual(query["sort"], ["CITED DESC"])
        sources.search("europe_pmc", "class size")
        self.assertNotIn("sort", parse_qs(urlsplit(get.call_args.args[1]).query))

    @patch.object(sources, "fetch_json")
    def test_supplement_is_separate_research_object(self, get):
        get.return_value = {"message": {"DOI": "10.1234/appendix", "title": ["Supplementary material to Orchard sensors"]}}
        self.assertEqual(sources.resolve("crossref", "10.1234/appendix")[0]["kind"], "other")


if __name__ == "__main__":
    unittest.main()
