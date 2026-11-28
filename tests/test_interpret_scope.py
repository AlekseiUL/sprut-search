import unittest

from sprut_search.interpret import plan, ranked, select_evidence


def source(title):
    return {"title": title, "kind": "publication"}


def at(text):
    return {"text": text, "locator": "results/p[2]", "section": "Results"}


class OriginalScopeTests(unittest.TestCase):
    def test_short_english_hint_is_public_but_does_not_remove_human_constraints(self):
        for q in ("Does mulching improve cherry yield in dry years?",
                  "Как мульчирование влияет на урожайность вишни в засушливые годы?"):
            with self.subTest(q=q):
                p = plan(q, "cherry yield")
                self.assertEqual(p["search_query"], "cherry yield")
                self.assertIsNone(p["fallback_query"])
                r = source("Cherry yield after rain and irrigation")
                self.assertIsNone(select_evidence(p, r, [at("Cherry yield increased after irrigation.")]))
                self.assertIsNone(select_evidence(p, r, [at("Cherry yield increased with mulch in wet years.")]))
                good = at("In dry years, mulch increased cherry yield relative to untreated plots.")
                self.assertEqual(select_evidence(p, r, [good]), good)

    def test_untranslated_restriction_is_exposed_and_can_never_be_filled_by_a_generic_hint(self):
        p = plan("Меняет ли мульчирование урожайность вишни при солонцеватости?", "cherry yield mulch")
        self.assertIn("солонцеватости", p["untranslated_terms"])
        r = source("Cherry yield with mulch")
        self.assertEqual(ranked(p, [r]), [r])
        self.assertIsNone(select_evidence(p, r, [at("Mulch increased cherry yield in this trial.")]))

    def test_purpose_expectation_and_observation_are_distinct(self):
        p, r = plan("Does white noise help sleep?"), source("White noise study")
        for s in ("Our team expected white noise improved sleep over time.",
                  "The objective was to establish whether white noise reduced sleep disruption.",
                  "We tested whether white noise improved sleep during naps.",
                  "It is hypothesized that white noise improved sleep."):
            with self.subTest(s=s):
                self.assertIsNone(select_evidence(p, r, [at(s)]))
        good = at("White noise improved sleep in the observed group compared with silence.")
        self.assertEqual(select_evidence(p, r, [good]), good)

    def test_a_title_about_the_outcome_only_is_not_the_requested_intervention(self):
        p = plan("Does orchard mulching increase cherry yield during drought?", "cherry yield")
        self.assertFalse(ranked(p, [source("Cherry yield in orchard soils under drought")]))
        self.assertTrue(ranked(p, [source("Orchard mulching and cherry yield during drought")]))

    def test_citation_request_does_not_become_a_scientific_measurement(self):
        q = "Как мульчирование влияет на урожайность вишни в засушливые годы?"
        more = q + " Приведи источник и укажи точное место у авторов."
        self.assertEqual(plan(q)["evidence_terms"], plan(more)["evidence_terms"])


class PavementScopeTests(unittest.TestCase):
    def setUp(self):
        self.question = ("Как светлое дорожное покрытие влияет на среднюю радиационную температуру "
                         "на уровне пешехода на солнце? Приведи источник.")
        self.p = plan(self.question)

    def test_local_search_and_bounded_public_alternative(self):
        self.assertEqual(set(self.p["evidence_terms"]), {"reflective", "pavement", "mrt", "pedestrian", "sunlight"})
        self.assertEqual(self.p["untranslated_terms"], [])
        self.assertIn("mean radiant temperature", self.p["search_query"])
        self.assertIn("thermal comfort", self.p["fallback_query"])
        self.assertIsNone(plan(self.question, "urban climate")["fallback_query"])

    def test_metric_in_title_and_broader_endpoint_as_candidate_only(self):
        precise = source("Pedestrian Tmrt over high-albedo sidewalks in full sun")
        broader = source("Pavement albedo and pedestrian thermal comfort")
        mismatches = [
            source("Pedestrian MRT indoors near radiant panels"),
            source("Outdoor reflective asphalt and indoor thermal comfort in buildings"),
            source("Road pavement reflectance and midday surface temperature"),
            source("Effect of reflective shade shelters on outdoor pedestrian MRT"),
            source("Thermal comfort above water-retaining pavement"),
        ]
        self.assertEqual(ranked(self.p, [*mismatches, broader, precise]), [precise, broader])
        self.assertIsNone(select_evidence(self.p, broader, [
            at("Reflective pavement reduced pedestrian air temperature in full sun."),
            at("Pedestrian thermal comfort improved above sunlit reflective pavement."),
            at("Pedestrian MRT decreased above the reflective pavement in the shade.")]))
        good = at("Pedestrian mean radiant temperature increased over light-coloured asphalt in full sun.")
        self.assertEqual(select_evidence(self.p, broader, [good]), good)

    def test_request_for_field_measurements_requires_measurement_of_the_named_metric(self):
        p = plan(self.question + " Есть ли прямые измерения?")
        self.assertTrue(p["requires_direct_measurement"])
        r = source("Field tests over light-coloured asphalt")
        for s in ("A model predicted that pedestrian MRT was higher above reflective pavement in sunlight.",
                  "In sunlight, simulated pedestrian MRT over reflective pavement was higher. "
                  "We measured air temperature with a probe.",
                  "Pedestrian MRT was higher above reflective pavement in sunlight."):
            self.assertIsNone(select_evidence(p, r, [at(s)]))
        observed = at("In sunlight we measured pedestrian MRT over reflective pavement and "
                      "the readings were higher than over untreated asphalt.")
        self.assertEqual(select_evidence(p, r, [observed]), observed)

    def test_excluded_outcome_does_not_become_a_required_term(self):
        p = plan("Do high-albedo pavements affect pedestrian MRT, rather than air temperature?")
        self.assertNotIn("air", p["evidence_terms"])
        good = at("At pedestrian height, MRT increased over the high-albedo pavement.")
        self.assertEqual(select_evidence(p, source("Pavement surfaces"), [good]), good)
