"""Keep the public contract of the original search routes and their rights gates."""
import unittest
from unittest.mock import Mock, patch

from sprut_search import catalog_core
from sprut_search.catalog import lookup
from sprut_search.registry import REGISTRY
from sprut_search.source_http import SourceError


class CoreCatalogTests(unittest.TestCase):
    def test_historical_names_and_policy_fields_survive(self):
        for source, cfg in REGISTRY.items():
            entry = catalog_core.ENTRIES[source]
            for key, value in cfg.items():
                self.assertEqual(entry[key], value)
            self.assertEqual(list(entry["operations"]), cfg["capabilities"])
            for op in entry["operations"].values():
                self.assertTrue(op["example"])
                self.assertTrue(op["terms_url"])

    def test_resolve_normalizes_and_verifies_identity_without_leaking_native_payloads(self):
        hit = dict(title="Research catalogues", doi="10.12345/works", kind="publication",
                   authors=["Author"], url="https://doi.org/10.12345/works",
                   abstract="RAW_PROTECTED_TEXT", other="RAW_PRIVATE_INFO")
        wrong = dict(hit,doi="10.12345/other")
        with patch("sprut_search.sources.resolve",return_value=[wrong,hit]) as resolve:
            out = catalog_core.execute("crossref","resolve_doi","https://doi.org/10.12345/WORKS",2,Mock())
        resolve.assert_called_once_with("crossref","10.12345/works")
        self.assertEqual([r["id"] for r in out],["10.12345/works"])
        self.assertEqual(out[0]["authors"],["Author"])
        self.assertNotIn("RAW_",repr(out))

    def test_catalog_preserves_the_specific_identifier_that_was_verified(self):
        s = dict(pmid="12",pmcid="PMC42",doi="10.12345/works",title="Stacks",url="https://doi.org/10.12345/works")
        with patch("sprut_search.sources.resolve",return_value=[s]):
            r = catalog_core.execute("europe_pmc","resolve_pmid","PMID: 12",1,Mock())[0]
            self.assertEqual((r["id"],r["doi"],r["pmcid"]),("12","10.12345/works","PMC42"))

    def test_locator_and_reuse_must_both_match(self):
        e = dict(text="We listed three indices for this catalogue.",locator="sec#r/p[1]",
                 url="https://europepmc.org/articles/PMC42#r",license_url="https://creativecommons.org/licenses/by/4.0/",
                 attribution="Example, A. Public catalogue study")
        with patch("sprut_search.sources.read_passages",return_value=[e]):
            v = catalog_core.execute("europe_pmc","read_licensed_passage","PMC42#sec#r/p[1]",1,Mock())[0]
            self.assertEqual(v["locator"],e["locator"])
            self.assertEqual(v["text"],e["text"])
            self.assertEqual(v["url"],e["url"])
            self.assertEqual(catalog_core.execute("europe_pmc","read_licensed_passage","PMC42#sec#r/p[2]",1,Mock()),[])
        with patch("sprut_search.sources.read_passages",return_value=[dict(e,license_url="unknown")]):
            with self.assertRaises(SourceError):
                catalog_core.execute("europe_pmc","read_licensed_passage","PMC42#sec#r/p[1]",1,Mock())

    def test_wrong_identifier_type_and_offline_make_no_call(self):
        with patch("sprut_search.sources.resolve") as resolve, patch("sprut_search.sources.search_core") as search:
            for source, op, val in [("eric","resolve_eric","PMC42"),("datacite","resolve_doi","26"),
                                    ("europe_pmc","resolve_pmid","ED123456")]:
                with self.subTest(op=op):
                    self.assertEqual(lookup(source,op,val)["status"],"invalid_input")
            self.assertEqual(lookup("crossref","search","libraries",profile="offline")["status"],"not_called")
            resolve.assert_not_called()
            search.assert_not_called()

    def test_search_uses_native_adapter_search_only(self):
        native = dict(title="Article 4", eric="EJ123456", url="https://eric.ed.gov/?id=EJ123456",kind="review")
        with patch("sprut_search.sources.search_core", return_value=[native]) as search, \
                patch("sprut_search.sources.search", side_effect=AssertionError("general search re-entered")):
            out = catalog_core.execute("eric","search","public catalogues",1,Mock())
            self.assertEqual(out[0]["id"],"EJ123456")
            search.assert_called_once_with("eric","public catalogues",1)
