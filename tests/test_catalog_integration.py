"""Regression coverage for cross-provider routing, identity and budgets."""
import io
import unittest
from unittest.mock import Mock, patch

from sprut_search import catalog_routing, catalog_statistics, source_http
from sprut_search.engine import Engine
from sprut_search.records import reconcile


class IntegrationTests(unittest.TestCase):
    def test_specialist_offline_and_manual_do_not_open_a_connection(self):
        with patch.object(source_http, "build_opener") as opener:
            offline = Engine("offline").research("Проверь карточку набора iris в OpenML, ID 61.")
            self.assertEqual((offline["profile"], offline["source"], offline["http_requests"]), ("offline", "openml", 0))
            manual = Engine().research("Найди патент EP1000000 в Espacenet.")
            self.assertEqual(manual["status"], "not_called")
            self.assertIn("EP1000000", manual["source_url"])
            opener.assert_not_called()
        self.assertIsNone(catalog_routing.route("Does NCT01234567 show a treatment effect?"))

    def test_named_country_lookup_does_not_forward_the_question(self):
        names = b'[{},[{"id":"ZZZ","name":"Example Land","region":{"id":"AAA"}}]]'
        row = b'[{},[{"countryiso3code":"ZZZ","date":"2020","value":42,"indicator":{"id":"SP.POP.TOTL","value":"People"},"country":{"value":"Example Land"}}]]'
        get = Mock(side_effect=[names, row])
        card, = catalog_statistics.execute("world_bank", "observation", "What about Example Land?/SP.POP.TOTL/2020", 1, get)
        self.assertEqual(card["id"], "ZZZ/SP.POP.TOTL/2020")
        self.assertNotIn("Example", str(get.call_args_list))
        self.assertEqual(get.call_count, 2)

    def test_merge_preserves_field_origins_and_native_ids_stay_namespaced(self):
        doi = "10.9999/fixture"
        a = dict(provider="crossref", source_url="https://example.org/a", title="Example publication", doi=doi)
        b = dict(a, provider="pubmed", source_url="https://example.org/b", pmid="56789", year=2020)
        joined, = reconcile([(a, 1), (b, 3)])
        self.assertEqual(joined["record_id"], "doi:" + doi)
        self.assertEqual({v["provider"] for v in joined["field_sources"]["title"]}, {"pubmed", "crossref"})
        self.assertEqual(joined["field_sources"]["year"], [dict(provider="pubmed", url=b["source_url"])])
        versions = [dict(provider=p, native_id="54", title="Example") for p in ("repo-one", "repo-two")]
        self.assertEqual(len(reconcile(list(zip(versions, [1, 1])))), 2)

    def test_network_budget_counts_actual_attempts(self):
        @source_http.bounded_run
        def run():
            for _ in range(12):
                source_http.fetch("crossref", "https://api.crossref.org/works")
            with self.assertRaisesRegex(source_http.SourceError, "budget_exhausted"):
                source_http.fetch("crossref", "https://api.crossref.org/works")
            return {}
        with patch.object(source_http, "build_opener") as opener:
            opener.return_value.open.side_effect = lambda *a, **kw: io.BufferedReader(io.BytesIO(b"{}"))
            self.assertEqual(run()["http_requests"], 12)
            self.assertEqual(opener.return_value.open.call_count, 12)

    def test_zenodo_oai_counts_as_an_operation_of_one_repository(self):
        directory = Engine().sources_status()["sources"]
        self.assertIn("oai_record", directory["zenodo"]["capabilities"])
        self.assertNotIn("zenodo_oai", directory)
