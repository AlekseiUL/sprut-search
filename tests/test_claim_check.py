"""Offline controls for proposition scope, attribution and identity."""
import unittest

from sprut_search.claim_check import assess
from sprut_search.interpret import plan, select_evidence


DOI = "10.1234/orchard"
RECORD = {"doi": DOI, "pmcid": "PMC10", "title": "Orchard observations"}
OBSERVATION = "In group A, mean height was 12 ± 2 cm (SD)."


def excerpt(text=OBSERVATION, **overrides):
    return {"text": text, "section": "Results", "locator": "sec#results/p[1]",
            "url": "https://europepmc.org/articles/PMC10#results", "pmcid": "PMC10",
            "license": "CC BY 4.0", "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "attribution": "June Orchard · Orchard observations", **overrides}


class ClaimCheckTests(unittest.TestCase):
    def test_grouped_measurement_is_a_reading_lead_for_the_requested_outcome(self):
        northern = excerpt("Northern (58.2 μg/m^(3)) and Central (46.6 μg/m^(3)) regions had the highest "
                           "PM_(2.5) in the survey.", locator="sec#measurements/p[1]")
        northern_other = excerpt("Northern region (107 μg/m^(3)) had the highest PM_(10) concentration "
                                 "in the survey.", locator="sec#measurements/p[2]")
        southern = excerpt("Southern (42 μg/m^(3)) had the highest PM_(2.5) concentration in the "
                           "southern region survey.", locator="sec#measurements/p[3]")
        discussion = excerpt("The PM_(2.5) concentration in the Northern region was discussed in the district survey.",
                             locator="sec#discussion/p[1]")
        for group, metric, value, first in (("Northern", "PM2.5", "58.2", northern),
                                            ("Northern", "PM2.5", "0.0582", northern),
                                            ("Southern", "PM2.5", "0.042", southern),
                                            ("Northern", "PM10", "0.107", northern_other)):
            with self.subTest(group=group, metric=metric, value=value):
                claim = (f"The mean {metric} concentration in the {group} region survey during "
                         f"2015–2019 was {value} mg/m³.")
                result = assess(claim, RECORD, [discussion, southern, northern_other, northern])
                self.assertEqual(result["verdict"], "insufficient")
                self.assertEqual(result["evidence"], [])
                self.assertEqual(result["review_passages"][0]["locator"], first["locator"])

    def test_retains_numeric_scope_and_exact_located_evidence(self):
        p = excerpt()
        for claim in (OBSERVATION, "Mean height in group A was 12 ± 2 cm (SD).",
                      "Mean height was 12 ± 2 cm (SD) in group A."):
            with self.subTest(claim=claim):
                result = assess(claim, RECORD, [p])
                self.assertEqual(result["verdict"], "supports")
                self.assertEqual(result["evidence"], [p])
                q = result["quantitative_context"]
                self.assertEqual((q["point_estimate"], q["plus_minus"], q["unit"], q["population_or_group"]),
                                 ("12", "2", "cm", "group A"))
                self.assertTrue(q["uncertainty_explicit"])
        self.assertEqual(assess("Mean height was 12 cm.", RECORD, [p])["verdict"], "insufficient")
        rate = "Mean wind speed was 3 m s^(-1)."
        checked = assess(rate, RECORD, [excerpt(rate)])["quantitative_context"]
        self.assertEqual(checked["statement"], rate)
        self.assertIsNone(checked["unit"])

    def test_numbered_definition_is_a_complete_statement(self):
        text = "F1. (meta)data are assigned a globally unique and persistent identifier"
        p = excerpt(text, section="The FAIR Guiding Principles", locator="boxed-text#bx2/p[2]")
        self.assertEqual(assess(text, RECORD, [p])["evidence"], [p])
        self.assertEqual(assess(text.replace("persistent", "temporary"), RECORD, [p])["verdict"], "insufficient")

    def test_diagnostics_for_nearby_context_do_not_make_it_evidence(self):
        p = excerpt()
        for old, new, reason in (("group A", "group B", "population_mismatch"),
                                 ("cm", "mm", "unit_mismatch"), ("SD", "SE", "uncertainty_mismatch")):
            result = assess(OBSERVATION.replace(old, new), RECORD, [p])
            self.assertEqual(result["reason"], reason)
            self.assertEqual(result["nearby_locations"][0]["locator"], p["locator"])
            self.assertEqual(result["evidence"], [])

    def test_contradiction_preserves_unit_group_uncertainty_and_numeric_roles(self):
        for claim, reason in ((OBSERVATION.replace("12", "21"), "different_value"),
                              (OBSERVATION.replace("± 2", "± 3"), "different_uncertainty")):
            with self.subTest(claim=claim):
                result = assess(claim, RECORD, [excerpt()])
                self.assertEqual((result["verdict"], result["reason"]), ("contradicts", reason))
        changes = (("group A", "group B"), ("SD", "SE"), ("cm", "m"), ("12", "12.0"),
                   ("mean", "median"), ("height", "weight"))
        for old, new in changes:
            with self.subTest(change=(old, new)):
                self.assertEqual(assess(OBSERVATION.replace(old, new), RECORD, [excerpt()])["verdict"], "insufficient")
        power = assess("Power in group A was 10 mW.", RECORD, [excerpt("Power in group A was 10 MW.")])
        self.assertEqual((power["verdict"], power["reason"]), ("contradicts", "different_scaled_value"))
        for claim, source in (("Group 2 reduced rainfall by 3%.", "Group 3 reduced rainfall by 2%."),
                              ("Mean height was 5–12 cm.", "Mean height was 6–12 cm.")):
            self.assertEqual(assess(claim, RECORD, [excerpt(source)])["verdict"], "insufficient")

    def test_si_scale_requires_a_complete_matching_proposition(self):
        p = excerpt("In group A, mean artificial brightness was 14 μcd/m^(2).")
        for draft, verdict in (("0.014 mcd/m²", "supports"), ("14 мккд/м²", "supports"),
                               ("14 мкд/м²", "contradicts"), ("−0.014 mcd/m²", "contradicts")):
            with self.subTest(draft=draft):
                result = assess("Mean artificial brightness in group A was " + draft + ".", RECORD, [p])
                self.assertEqual(result["verdict"], verdict)
                self.assertEqual(result["evidence"], [p])
                self.assertEqual(result["quantitative_context"]["unit"], "μcd/m^(2)")
        for claim in ("In group B, mean artificial brightness was 14 мкд/м².",
                      "In group A, median artificial brightness was 14 мкд/м².",
                      "In group A, mean artificial brightness was 14 µg/m².",
                      "In group A, mean artificial brightness was 0.014000 mcd/m².",
                      "In group A, mean artificial brightness was 0.014 ± 0.001 mcd/m²."):
            self.assertEqual(assess(claim, RECORD, [p])["verdict"], "insufficient")

    def test_literal_differences_do_not_prove_coexisting_observations_disagree(self):
        for draft, source in (
                ("Some particles were 9 mg.", "Some particles were 1 g."),
                ("One sample was 5 mg.", "One sample was 1 g."),
                ("One sample was 2 g.", "One sample was 1 g."),
                ("In group A, mean mass was 0.01 g.", "In group A, mean mass was 10.1 mg."),
                ("Mean mass was 10 mg.", "Mean mass was 10.4 mg."),
                ("Some particles increased in mass.", "Some particles decreased in mass.")):
            with self.subTest(draft=draft):
                checked = assess(draft, RECORD, [excerpt(source)])
                self.assertEqual(checked["verdict"], "insufficient")
                self.assertEqual(checked["evidence"], [])

    def test_direction_distinguishes_no_increase_from_a_reduction(self):
        obs = "In adults, treatment reduced sleep duration by 10%."
        self.assertEqual(assess(obs.replace("reduced", "increased"), RECORD, [excerpt(obs)])["verdict"], "contradicts")
        self.assertEqual(assess(obs.replace("10%", "10 percent"), RECORD, [excerpt(obs)])["verdict"], "supports")
        for claim, source, verdict in (
                ("Mulch increased water loss.", "Mulch did not increase water loss.", "contradicts"),
                ("Mulch did not reduce water loss.", "Mulch did not increase water loss.", "insufficient"),
                ("Mulch did not increase water loss.", "Mulch decreased water loss.", "insufficient"),
                ("Mulch increased water loss.", "A windbreak decreased water loss in plots without mulch.", "insufficient"),
                ("В группе A урожайность была выше.", "В группе A урожайность была ниже.", "contradicts"),
                ("Treatment never increased water loss.", "Treatment never decreased water loss.", "insufficient"),
                ("Treatment increased water loss.", "Treatment was associated with lower water loss.", "insufficient")):
            with self.subTest(claim=claim, source=source):
                self.assertEqual(assess(claim, RECORD, [excerpt(source)])["verdict"], verdict)

    def test_locator_never_masks_conflicting_locations(self):
        p = excerpt()
        reversal = excerpt(OBSERVATION.replace("12", "10"), locator="sec#results/p[7]")
        result = assess(OBSERVATION, RECORD, [p, reversal], locator=p["locator"])
        self.assertEqual(result["reason"], "conflicting_passages")
        self.assertEqual(result["evidence"], [p, reversal])
        self.assertEqual(assess(OBSERVATION, RECORD, [p], locator="absent")["reason"], "locator_unavailable")

    def test_no_proof_from_background_aim_or_qualified_statement(self):
        for p in (excerpt(section="Background"), excerpt("We hypothesized the following. " + OBSERVATION),
                  excerpt(OBSERVATION + " However, this was a preliminary interpretation."),
                  excerpt(OBSERVATION.replace("group A", "both groups"))):
            with self.subTest(p=p):
                self.assertEqual(assess(OBSERVATION, RECORD, [p])["verdict"], "insufficient")
        p = excerpt("Mean height was 12 cm. A different outcome had SD of 5%.")
        quantities = assess("Mean height was 12 cm.", RECORD, [p])["quantitative_context"]
        self.assertFalse(quantities["uncertainty_explicit"])

    def test_rights_identity_and_integrity(self):
        for p in (excerpt(pmcid="PMC11"), excerpt(doi="10.2222/other"), excerpt(pmcid="NA"),
                  excerpt(pmcid=""), excerpt(attribution=""), excerpt(locator=""),
                  excerpt(license_url="https://creativecommons.org/licenses/by-nc/4.0/"),
                  excerpt(license="all rights reserved")):
            self.assertEqual(assess(OBSERVATION, RECORD, [p])["reason"], "no_eligible_passage")
        for record in ({**RECORD, "integrity": "corrected"}, {**RECORD, "identity_conflict": True}):
            self.assertEqual(assess(OBSERVATION, record, [excerpt()])["verdict"], "insufficient")

    def test_table_cell_needs_full_caption_row_header_and_unit(self):
        t = {"caption": "Summer survey", "column": "Height, mean ± SD (cm)", "row": "Group A",
             "value": "12 ± 2", "label": "Table 1", "note": "Only sunny days were sampled.",
             "row_headers": ["Group"]}
        claim = "Summer survey | Group A | Height, mean ± SD (cm) | 12 ± 2"
        cell = excerpt("Table 1. " + claim, table=t, kind="table_cell")
        good = assess(claim, RECORD, [cell])
        self.assertEqual(good["verdict"], "supports")
        self.assertEqual(good["quantitative_context"]["row"], "Group A")
        self.assertEqual(good["quantitative_context"]["note"], t["note"])
        self.assertEqual(good["scope"], "reported_table_cell")
        self.assertEqual(assess(claim + " | Only rainy days were sampled.", RECORD, [cell])["evidence"], [])
        self.assertEqual(assess(claim.replace("12", "14"), RECORD, [cell])["verdict"], "contradicts")
        for source_word, claim_word in (("Summer", "Winter"), ("Group A", "Group B"), ("cm", "m"), ("SD", "SE")):
            self.assertEqual(assess(claim.replace(source_word, claim_word), RECORD, [cell])["verdict"], "insufficient")
        self.assertEqual(assess("Height was 12 ± 2.", RECORD, [cell])["verdict"], "insufficient")

    def test_mismatched_exposure_and_count_fixture(self):
        question = plan("Does mulch reduce water loss?")
        for text in ("The plots contained no mulch, and a windbreak reduced water loss by twelve percent.",
                     "In plots with mulch, windbreaks reduced water loss.",
                     "Windbreaks reduced water loss in mulched plots.",
                     "Water loss was reduced by windbreaks in mulched plots.",
                     "We used mulch whereas windbreaks reduced water loss."):
            self.assertIsNone(select_evidence(question, RECORD, [excerpt(text)]))
        count = plan("How many thermometers were used in the orchard plots?")
        p = excerpt("Each orchard plot used three independent thermometers.", section="Methods")
        self.assertEqual(select_evidence(count, RECORD, [p]), p)
        for text in ("Three orchard plots used thermometers.", "Each orchard plot used thermometers in 2019.",
                     "We planned to equip each orchard plot with three thermometers."):
            self.assertIsNone(select_evidence(count, RECORD, [excerpt(text)]))
        pooled = plan("How many studies were used in the orchard plots?")
        self.assertIsNone(select_evidence(pooled, RECORD, [excerpt("Three studies were used in the orchard plots.")]))


class ReportedRanges(unittest.TestCase):
    def test_exact_scope_and_both_endpoints(self):
        text = "Plant mass in the data set ranged from 0.005 g to 5.816 g."
        cases = (
            ("0.005 g to 5.816 g", "supports"),
            ("5 mg to 5816 mg", "supports"),
            ("0.005 mg to 5.816 mg", "contradicts"),
            ("5 mg to 5.816 mg", "contradicts"),
            ("0.005 mg to 5816 mg", "contradicts"),
            ("5.000 mg to 5816 mg", "insufficient"),
            ("5 mg to 5816 m", "insufficient"),
            ("5.816 g to 0.005 g", "insufficient"),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                result = assess(text.replace("0.005 g to 5.816 g", value), RECORD, [excerpt(text)])
                self.assertEqual(result["verdict"], expected)
                if expected != "insufficient":
                    limits = result["quantitative_context"]["reported_interval"]
                    self.assertEqual([endpoint["value"] for endpoint in limits], ["0.005", "5.816"])
        self.assertEqual(assess(text.replace("Plant", "Seed"), RECORD, [excerpt(text)])["verdict"], "insufficient")

    def test_full_reported_range_keeps_context_and_internal_references(self):
        first = "The early records could have been affected by missing values ([ref: Fig 3]). "
        measured = ("Based on our model results, we estimate that fragments weighing "
                    "1.1–4.9 million tonnes (mean = 2.3 million tonnes) were present in 2019 ([ref: Table 1]).")
        source = excerpt(first + measured)
        printed = (first + measured).replace("[ref: Fig 3]", "Fig 3").replace("[ref: Table 1]", "Table 1")
        for new_unit, verdict in (("million tonnes", "supports"), ("million kilograms", "contradicts"),
                                  ("billion kilograms", "supports")):
            with self.subTest(unit=new_unit):
                result = assess(printed.replace("million tonnes", new_unit, 1), RECORD, [source])
                self.assertEqual(result["verdict"], verdict)
                self.assertEqual(result["evidence"], [source])
                self.assertEqual(result["quantitative_context"]["scope"], "reported_interval")
        for unsupported in (measured, printed.replace("were present", "were measured"),
                            printed.replace("in 2019", "in 2010"), printed.replace("Fig 3", "Fig 2"),
                            printed.replace("our model results", "direct weighing")):
            self.assertEqual(assess(unsupported, RECORD, [source])["verdict"], "insufficient")
        for blocked in (dict(source, requires_context_review=True), dict(source, section="Introduction"),
                        dict(source, text=source["text"].replace("[ref: Table 1]", "[ref: 1]"))):
            self.assertEqual(assess(blocked["text"], RECORD, [blocked])["verdict"], "insufficient")

    def test_interval_inclusion_does_not_establish_exact_endpoints(self):
        for frame in ("The observed range included", "The measured range extended beyond",
                      "The feasible range contains", "The range must exceed"):
            with self.subTest(frame=frame):
                source = excerpt(frame + " 1–2 kg.")
                self.assertEqual(assess(frame + " 1–2 g.", RECORD, [source])["verdict"], "insufficient")
