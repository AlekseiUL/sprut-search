"""Original bibliographic examples, independent of live provider rankings."""
import unittest

from sprut_search.interpret import plan, ranked, select_evidence, summarize


def record(title, **fields):
    return {"title": title, "kind": "publication", **fields}


def excerpt(text, locator="sec#findings/p[1]", section="Results"):
    return {"text": text, "locator": locator, "section": section}


class PlanningTests(unittest.TestCase):
    def test_unclear_object_in_both_languages(self):
        for question in ("Поищи про это", "Как это работает?", "Научные работы", "Найди что-нибудь интересное",
                         "Find open datasets",
                         "Find some papers", "Does it work?", "Look into this method for sleep"):
            with self.subTest(question=question):
                self.assertTrue(plan(question)["clarification"])
        self.assertTrue(plan("Как меняется орбита кометы?", query_en="please")["clarification"])

    def test_question_planning_is_independent_of_fixtures(self):
        ru = plan("Какие исследования есть про городской остров тепла в Марокко?")
        en = plan("Find studies on the urban heat island in Morocco")
        self.assertEqual(ru["query_terms"], en["query_terms"])
        self.assertEqual(ru["clarification"], None)
        self.assertNotIn("10.", ru["search_query"])

    def test_unknown_words_and_host_translation(self):
        ru = "Как различить эоловые и аллювиальные отложения?"
        self.assertIn("аллювиальные", plan(ru)["search_query"])
        translated = plan(ru, "distinguish aeolian and alluvial deposits")
        self.assertIn("alluvial", translated["query_terms"])
        self.assertEqual(translated["language"], "ru")

    def test_requesting_tool_vs_literature_about_tools(self):
        self.assertEqual(plan("Find software for flow cytometry")["kind"], "software")
        self.assertEqual(plan("Find papers about software for flow cytometry")["kind"], "publication")
        self.assertEqual(plan("Найди наборы данных по микропластику")["kind"], "dataset")

    def test_only_explicit_discovery_can_finish_with_a_bibliography(self):
        for q in ("Find papers on solar dryers", "Найди открытые наборы данных о солнечной энергии",
                  "Find open source software for astronomical image stacking"):
            self.assertTrue(plan(q)["discovery_only"])
        for q in ("Find studies on solar dryers and summarize their conclusions",
                  "Which studies found higher scores for retrieval practice?",
                  "Which papers show that beaver dams increase stream temperature?",
                  "Какие работы по солнечной энергии? Объясни их выводы.",
                  "Does caffeine affect sleep duration?"):
            self.assertFalse(plan(q)["discovery_only"])

    def test_inclusive_publication_bounds(self):
        cases = [
            ("Find studies published after 2020 on mycorrhiza", (2021, None)),
            ("Найди статьи с 2019 по 2023 о микропластике", (2019, 2023)),
            ("Papers published between 2010 and 2015 on comet tails", (2010, 2015)),
            ("Climate during droughts in 2020", (None, None)),
        ]
        for question, bounds in cases:
            with self.subTest(question=question):
                p = plan(question)
                self.assertEqual((p["year_from"], p["year_to"]), bounds)
        self.assertTrue(plan("Find studies from 2021 to 2017 on lichens")["clarification"])

    def test_fair_item_focus_is_not_a_substitute_for_other_questions(self):
        for q in ("What does F1 mean in FAIR?", "Что означает F1 в FAIR и где это сказано?",
                  "Что означает F1 в принципах FAIR? Объясни в одном предложении и покажи, где это написано."):
            self.assertEqual(plan(q)["fair_item"], "F1")
        for q in ("Does FAIR F1 increase citation rates?", "Does fairness affect F1 scores?",
                  "Compare F1 and F2 in FAIR"):
            self.assertIsNone(plan(q)["fair_item"])


class RetrievalTests(unittest.TestCase):
    def test_wording_prefers_original_over_a_more_widely_indexed_review(self):
        p = plan("Что означает F1 в FAIR?")
        original = record("FAIR guiding principles for repository records", record_id="original",
                          source_ranks={"europe_pmc": 1})
        review = record("A review of the FAIR guiding principles", kind="review", record_id="review",
                        source_ranks={"europe_pmc": 2, "crossref": 1})
        late = record("A workshop on the FAIR guiding principles", record_id="workshop",
                      source_ranks={"europe_pmc": 5, "crossref": 2})
        self.assertEqual(ranked(p, [late, review, original])[0], original)

    def test_filter_and_rank_direct_matches(self):
        p = plan("Find studies about beavers and stream temperature")
        all_terms = record("Stream temperature downstream of beavers", record_id="B")
        partial = record("Seasonal temperature in a stream", record_id="C")
        irrelevant = record("Education and beavers", record_id="A", source_ranks={"index": 1})
        candidates = [partial, irrelevant, all_terms]
        self.assertEqual(ranked(p, candidates), [all_terms, partial])
        self.assertEqual(ranked(p, reversed(candidates)), [all_terms, partial])

    def test_two_subjects_are_needed(self):
        self.assertEqual(ranked(plan("caffeine sleep"), [record("Sleep duration in children")]), [])

    def test_an_explicit_outcome_or_country_cannot_be_dropped(self):
        self.assertEqual(ranked(plan("How do beaver dams affect stream temperature?"),
                                [record("Stream habitat creation and beaver dams")]), [])
        self.assertEqual(ranked(plan("Find urban heat island studies in Morocco"),
                                [record("Urban heat island exposure in Sweden")]), [])

    def test_tail_order_and_object_types(self):
        p = plan("Find datasets on moth migration")
        common = {"title": "Moth migration", "kind": "dataset"}
        a = dict(common, record_id="a", source_ranks={"index1": 2})
        b = dict(common, record_id="b", source_ranks={"index2": 4, "index3": 5})
        c = dict(common, record_id="c", source_ranks={"index1": 2})
        different = dict(common, kind="review", record_id="d")
        self.assertEqual(ranked(p, [c, different, b, a]), [b, a, c])

    def test_no_claim_without_readable_locator_and_scope(self):
        p = plan("Does caffeine affect sleep?")
        r = record("Caffeine and sleep")
        self.assertIsNone(select_evidence(p, r, []))
        self.assertIsNone(select_evidence(p, r, [excerpt("Caffeine reduced sleep.", "")]))
        self.assertIsNone(select_evidence(p, r, [excerpt("Sleep duration was reduced.")]))

    def test_methods_question_matches_a_concrete_observation_in_past_tense(self):
        p = plan("Which thermometers were used in the orchard plots?")
        passage = excerpt("Each orchard plot used three independent thermometers.", section="Methods")
        self.assertIs(select_evidence(p, record("Orchard temperatures"), [passage]), passage)

    def test_extracts_observation_not_hypothesis_or_partial_sentence(self):
        p = plan("Does caffeine reduce sleep duration?")
        r = record("Caffeine and sleep duration")
        answer = excerpt("In this sample caffeine reduced sleep duration relative to placebo.")
        poor = [excerpt("Caffeine and sleep duration are topics of interest."),
                excerpt("We enrolled adults with higher caffeine use and short sleep duration.", section="Methods"),
                excerpt("We hypothesized caffeine reduced sleep duration."),
                excerpt("Caffeine reduced sleep duration…")]
        self.assertIsNone(select_evidence(p, r, poor))
        self.assertEqual(select_evidence(p, r, [*poor, answer]), answer)
        self.assertEqual(summarize(p, answer), answer["text"])

    def test_evidence_cannot_combine_terms_and_an_unrelated_outcome(self):
        p = plan("Does coffee improve sleep?")
        r = record("Sleep and coffee")
        for text in ("For coffee, sleep outcomes were not assessed. Higher numbers indicate better performance in navigation.",
                     "Neither higher coffee intake nor reduced sleep duration was assessed."):
            self.assertIsNone(select_evidence(p, r, [excerpt(text)]))

    def test_quantitative_and_integrity_limits(self):
        r = record("Caffeine and sleep duration")
        q = excerpt("Caffeine reduced sleep duration by eight minutes in our sample.")
        self.assertIsNone(select_evidence(plan("How much does caffeine reduce sleep duration?"), r, [q]))
        for integrity in ("retracted", "retraction_notice", "expression_of_concern", "correction_notice"):
            self.assertIsNone(select_evidence(plan("Does caffeine affect sleep?"),
                                               dict(r, integrity=integrity), [q]))

    def test_fair_translation_requires_observed_statement(self):
        p = plan("Что означает F1 в принципах FAIR?")
        r = record("A discussion of the FAIR principles")
        partial = excerpt("F1. The identifier was missing from our sample.")
        self.assertIsNone(select_evidence(p, r, [partial]))
        self.assertEqual(summarize(p, partial), partial["text"])
        self.assertIsNone(select_evidence(p, r, [
            excerpt("F2. Data and metadata must receive a persistent and globally unique identifier.")]))
        statement = excerpt("F1. Data and metadata must receive a persistent and globally unique identifier.")
        self.assertIs(select_evidence(p, r, [statement]), statement)
        self.assertIn("глобально уникальный", summarize(p, statement))
        self.assertIsNone(select_evidence(p, record("Motor racing"), [statement]))
        altered = dict(statement, text=statement["text"] + " This summary misstates the principle.")
        self.assertIsNone(select_evidence(p, r, [altered]))
