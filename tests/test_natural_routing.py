"""From a public natural-language question to the exact World Bank observation."""
import json
import unittest
from unittest.mock import patch

from sprut_search import catalog_routing, world_bank
from sprut_search.engine import Engine


def country(iso3, iso2, name):
    return dict(id=iso3, iso2Code=iso2, name=name, region={"id": "A"})


ARM = country("ARM", "AM", "Armenia")
ISL = country("ISL", "IS", "Iceland")
GUY = country("GUY", "GY", "Guyana")
TABLE = [{}, [ARM, ISL, GUY, country("GIN", "GN", "Guinea"), country("GNB", "GW", "Guinea-Bissau"),
             country("PNG", "PG", "Papua New Guinea"), country("NZL", "NZ", "New Zealand"),
             country("COG", "CG", "Congo, Rep."), country("COD", "CD", "Congo, Dem. Rep."),
             country("TTO", "TT", "Trinidad and Tobago"), country("GEO", "GE", "Georgia")]]


class NaturalObservations(unittest.TestCase):
    def test_research_converts_name_and_unit_to_a_single_verified_record(self):
        for text, expected in [
            ("Сколько человек жило в Армении в 2021 году по данным Всемирного банка?", ARM),
            ("Какой была численность населения Армении в 2021 году?", ARM),
            ("Скажи, пожалуйста, сколько человек жило в Армении в 2021 году?", ARM),
            ("What was Iceland's total population in 2021?", ISL),
            ("How many inhabitants lived in Guyana in 2021?", GUY),
        ]:
            with self.subTest(question=text):
                seen = []
                def provider(profile, url, **options):
                    seen.append(url)
                    if "/indicator/" not in url:
                        return json.dumps(TABLE).encode()
                    value = {"indicator": {"id": "SP.POP.TOTL", "value": "Population, total"},
                             "country": {"value": expected["name"]}, "countryiso3code": expected["id"],
                             "date": "2021", "value": 123}
                    return json.dumps([{}, [value]]).encode()
                with patch("sprut_search.source_http.fetch", side_effect=provider):
                    report = Engine().research(text, limit=1)
                self.assertEqual(report["status"], "ok", report)
                row, = report["records"]
                self.assertEqual((row["id"], row["unit"], row["value"]), (expected["id"]+"/SP.POP.TOTL/2021", "people", 123))
                self.assertEqual(len(seen), 2)
                self.assertEqual(seen[0], "https://api.worldbank.org/v2/country?format=json&per_page=350")
                self.assertIn("/country/"+expected["id"]+"/indicator/", seen[1])

    def test_complete_country_name_and_compounds(self):
        for phrase, ids in [("Гвинее", {"GIN"}), ("Guinea-Bissau", {"GNB"}), ("Новой Зеландии", {"NZL"}),
                            ("Грузии и Армении", set()), ("the city of Gyumri in Armenia", set()),
                            ("Конго", set()), ("Trinidad and Tobago", {"TTO"}), ("Armenia 5–14", set())]:
            with self.subTest(phrase=phrase):
                self.assertEqual(world_bank.country_ids(phrase, TABLE[1]), ids)

    def test_unavailable_geography_asks_for_a_name_after_directory_only(self):
        for text in ["What was the population of Armenia and Iceland in 2021?",
                     "Сколько человек жило в Ереване в 2021 году?",
                     "What was the population of Armenia (5–14) in 2021?"]:
            with self.subTest(text=text), patch("sprut_search.source_http.fetch", return_value=json.dumps(TABLE).encode()) as get:
                report = Engine().research(text)
                self.assertEqual(report["status"], "needs_clarification")
                self.assertTrue(report["clarification"])
                self.assertFalse(report["records"])
                self.assertEqual(get.call_count, 1)
                self.assertNotIn("/indicator/", get.call_args.args[1])

    def test_scientific_questions_and_default_indicator_are_distinct(self):
        for text in ["How does migration affect Armenia's population?", "What was the population growth rate in Armenia in 2021?",
                     "What was the population of women in Armenia in 2021?", "What was the study population in the 2021 trial?",
                     "Сколько пациентов было в Армении в 2021 году?", "Сколько человек жило в Армении по данным переписи 2021 года?"]:
            with self.subTest(text=text):
                self.assertIsNone(catalog_routing.route(text))
        with patch("sprut_search.source_http.fetch") as get:
            for text in ["What was the World Bank urban population of Armenia in 2021?",
                         "What was Armenia's population?", "What was the population in 2021?",
                         "Какова численность населения Армении в 2020 и 2021 годах?",
                         "What was the population of Armenia since 2000?"]:
                with self.subTest(text=text):
                    self.assertEqual(Engine().research(text)["status"], "needs_clarification")
            get.assert_not_called()

    def test_exact_series_and_privacy(self):
        self.assertEqual(catalog_routing.route("Population of Benin 2021"),
                         ("world_bank", "observation", "Benin/SP.POP.TOTL/2021"))
        self.assertEqual(catalog_routing.route("Население Гана 2020"),
                         ("world_bank", "observation", "Гана/SP.POP.TOTL/2020"))
        self.assertEqual(catalog_routing.route("World Bank NY.GDP.PCAP.CD for ARM in 2021"),
                         ("world_bank", "observation", "ARM/NY.GDP.PCAP.CD/2021"))
        self.assertEqual(catalog_routing.route("How large was the population of Japan in 2019 in the World Bank SP.POP.TOTL series?"),
                         ("world_bank", "observation", "Japan/SP.POP.TOTL/2019"))
        q = "What was Armenia's population in 2021?"
        with patch("sprut_search.source_http.fetch") as get:
            dry = Engine().research(q, dry_run=True)
            self.assertEqual(dry["plan"]["providers"], ["world_bank"])
            self.assertEqual(Engine("offline").research(q)["http_requests"], 0)
            self.assertEqual(Engine().research("Confidential: "+q)["status"], "needs_clarification")
            get.assert_not_called()
