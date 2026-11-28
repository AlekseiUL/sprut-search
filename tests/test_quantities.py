"""Literal quantity comparisons stay independent of scientific claim verification."""
import unittest

from sprut_search.quantities import check_quantity


class Quantities(unittest.TestCase):
    def test_falchi_prefix_and_independent_mass_concentration(self):
        for source, correct, wrong in (
                ("14 μcd/m²", "0,014 мкд/м²", "14 мкд/м²"),
                ("688 µcd/m^(2)", "688 микрокандел на квадратный метр", "0.688 µcd/m²"),
                ("64.78 µg/m³", "0.06478 mg/m3", "64.78 mg/m³"),
                ("1 mg/L", "1 g/m³", "1 kg/m³"),
                ("−3 ug/mL", "-3 mg/L", "+3 mg/L"),
                ("10 μcd m−2", "10 ucd/m^2", "10 mcd/m²"),
                ("1 cm²", "100 mm^2", "10 mm²")):
            with self.subTest(source=source):
                result = check_quantity(source, correct)
                self.assertEqual((result["scope"], result["http_requests"], result["comparison"]),
                                 ("quantity_only", 0, "equivalent"))
                self.assertEqual(check_quantity(source, wrong)["comparison"], "different_value")

    def test_dimension_and_notation_are_not_inferred(self):
        self.assertEqual(check_quantity("14 μcd/m²", "14 μg/m²")["comparison"], "different_dimension")
        for bad in ("14 m", "14 cd", "14 cd/m³"):
            self.assertEqual(check_quantity("14 μcd/m²", bad)["comparison"], "different_dimension")
        for bad in ("14 µcd/m² per year", "14", "14–688 μcd/m²", "14 ± 1 µcd/m²",
                    "<14 µcd/m²", "1,234 mg", "1 234 mg", "1e9999 mg", "nan mg", None, ["14 mg"]):
            with self.subTest(value=bad):
                self.assertEqual(check_quantity("14 μcd/m²", bad)["comparison"], "unrecognized")
        self.assertEqual(check_quantity("1 mW", "1 MW")["comparison"], "different_value")
        self.assertEqual(check_quantity("1 µg/mL", "1 mg/L")["comparison"], "equivalent")

    def test_scaling_retains_decimal_digits_and_sign(self):
        raw = "12345678901234567890123456789012"
        self.assertEqual(check_quantity(raw + " mg", raw + "000 µg")["comparison"], "equivalent")
        self.assertEqual(check_quantity(raw + " mg", raw + "001 µg")["comparison"], "different_value")
        result = check_quantity("14 мккд/м²", "14 мкд/м²")
        self.assertEqual(result["reported"]["unit"], "мккд/м²")
        self.assertEqual(result["reported"]["base_value"], "0.000014")
        self.assertEqual(result["draft"]["base_value"], "0.014")
