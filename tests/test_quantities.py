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

    def test_temperature_scales_require_explicit_comparable_units(self):
        equivalent = check_quantity("-0.56 °C", "−0,56 °С")
        self.assertEqual(equivalent["comparison"], "equivalent")
        self.assertEqual(equivalent["draft"]["unit"], "°С")
        self.assertEqual(check_quantity("-0.56 °C", "+0.56 °С")["comparison"], "different_value")
        self.assertEqual(check_quantity("32 °F", "32 °F")["comparison"], "equivalent")
        for source, draft in (("0 °C", "273.15 K"), ("1 K", "1 °С"), ("0 °С", "32 °F"),
                              ("32 °F", "273.15 K"), ("-0.56 (0.15)", "−0,56 °С")):
            with self.subTest(source=source, draft=draft):
                self.assertEqual(check_quantity(source, draft)["comparison"], "unrecognized")

    def test_angular_diameter_is_distinct_from_elapsed_time(self):
        for source, draft in (("42 μas", "0.042 mas"), ("51.8 µas", "0.0000518 arcsec"),
                              ("2.3 microarcseconds", "2.3 μarcsec")):
            with self.subTest(source=source, draft=draft):
                self.assertEqual(check_quantity(source, draft)["comparison"], "equivalent")
        self.assertEqual(check_quantity("51.8 µas", "51.8 mas")["comparison"], "different_value")
        self.assertEqual(check_quantity("1 arcsec", "1 s")["comparison"], "different_dimension")
        self.assertEqual(check_quantity("1 as", "1 arcsec")["comparison"], "unrecognized")

    def test_parsec_prefixes_preserve_case_and_length_family(self):
        for source, draft in (("410 Mpc", "0.410 Gpc"), ("410 Мпк", "0,410 Гпк"),
                              ("2 kpc", "2000 пк"), ("1 кпк", "1000 pc")):
            with self.subTest(source=source, draft=draft):
                result = check_quantity(source, draft)
                self.assertEqual((result["comparison"], result["reported"]["base_unit"]), ("equivalent", "pc"))
        self.assertEqual(check_quantity("410 Mpc", "410 Gpc")["comparison"], "different_value")
        self.assertEqual(check_quantity("410 Мпк", "410 Гпк")["comparison"], "different_value")
        self.assertEqual(check_quantity("1 pc", "1 s")["comparison"], "different_dimension")
        for unit in ("mpc", "мпк", "Kpc", "MPc", "km", "Mpc/s"):
            self.assertEqual(check_quantity("1 Mpc", "1 " + unit)["comparison"], "unrecognized")

    def test_scaling_retains_decimal_digits_and_sign(self):
        raw = "12345678901234567890123456789012"
        self.assertEqual(check_quantity(raw + " mg", raw + "000 µg")["comparison"], "equivalent")
        self.assertEqual(check_quantity(raw + " mg", raw + "001 µg")["comparison"], "different_value")
        result = check_quantity("14 мккд/м²", "14 мкд/м²")
        self.assertEqual(result["reported"]["unit"], "мккд/м²")
        self.assertEqual(result["reported"]["base_value"], "0.000014")
        self.assertEqual(result["draft"]["base_value"], "0.014")

    def test_metric_mass_spelling_and_scale_are_exact(self):
        for source, correct, wrong in (
            ("1 t", "1000 kg", "1 kg"),
            ("1.1 million tonnes", "1.1 billion kilograms", "1.1 million kilograms"),
            ("4,9 млн тонн", "4.9 млрд кг", "4,9 млн кг"),
            ("2.3 metric tons", "2300 kilograms", "2.3 kilograms"),
            ("0.005 grams", "5 milligrams", "0.005 milligrams"),
        ):
            with self.subTest(source=source):
                result = check_quantity(source, correct)
                self.assertEqual((result["comparison"], result["reported"]["base_unit"],
                                  result["reported"]["unit"]), ("equivalent", "kg", source.split(" ", 1)[1]))
                self.assertEqual(check_quantity(source, wrong)["comparison"], "different_value")
        for ambiguous in ("2 tons", "2 ton", "2 long tons", "2 short tons", "2 m tons", "2 million million kg"):
            self.assertEqual(check_quantity(ambiguous, "2000 kg")["comparison"], "unrecognized")
