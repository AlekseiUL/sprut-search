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


class FrameworkDiscovery(unittest.TestCase):
    @staticmethod
    def feed(rows, comments=None):
        import xml.etree.ElementTree as xml
        feed = xml.Element("feed", xmlns="http://www.w3.org/2005/Atom")
        for i, (title, abstract, author) in enumerate(rows):
            entry = xml.SubElement(feed, "entry")
            xml.SubElement(entry, "id").text = f"https://arxiv.org/abs/2211.1000{i}v2"
            xml.SubElement(entry, "title").text = title
            xml.SubElement(entry, "summary").text = abstract
            xml.SubElement(entry, "published").text = "2022-01-01"
            if author:
                xml.SubElement(xml.SubElement(entry, "author"), "name").text = author
            if comments and i in comments:
                xml.SubElement(entry, "{http://arxiv.org/schemas/atom}comment").text = comments[i]
        return xml.tostring(feed)

    def test_search_and_research_verify_abstract_identity_topic_and_keep_uncertainty(self):
        from urllib.parse import parse_qs, urlsplit
        from sprut_search.brief import brief_report
        feed = self.feed([
            ("Spring temperatures", "We ran BrightScope on lakes. Water warmed in spring.", "A. Author"),
            ("Lake sediments", "We did not use BrightScope to measure lakes.", "B. Author"),
            ("Lake sediments", "BrightSCOPE is a different model used for lakes.", "C. Author"),
            ("Ocean sediment", "We used BrightScope to model oceans.", "D. Author"),
            ("Lake bathymetry", "We used BrightScope for lakes.", None),
        ])
        q = "В каких работах использовали фреймворк BrightScope для изучения озёр? Укажи для каждой, где это видно."
        with patch("sprut_search.source_http.fetch", return_value=feed) as get:
            research = Engine().research(q, query_en="BrightScope lakes")
            search = Engine().search(q, query_en="BrightScope lakes")
        self.assertEqual(get.call_count, 2)
        self.assertEqual(parse_qs(urlsplit(get.call_args.args[1]).query)["search_query"],
                         ['abs:"BrightScope" AND all:"lakes"'])
        self.assertEqual((research["status"], search["status"]), ("partial", "ok"))
        self.assertEqual([r["title"] for r in research["records"]], ["Spring temperatures", "Lake sediments", "Lake bathymetry"])
        self.assertEqual([r["title"] for r in search["records"]], [r["title"] for r in research["records"]])
        self.assertNotIn("review_passages", search)
        self.assertTrue(all(r["read_scope"] == "metadata" for r in search["records"]))
        self.assertEqual(research["records"][-1]["read_scope"], "metadata")
        brief = brief_report(research)
        self.assertEqual(brief["findings"], [])
        yes, no = brief["manual_review"]
        self.assertEqual((yes["attribution"], yes["locator"], yes["url"], yes["license_url"]),
                         ("A. Author", "abstract/sentence[1]", "https://arxiv.org/abs/2211.10000v2",
                          "https://creativecommons.org/publicdomain/zero/1.0/"))
        self.assertIn("not use", no["text"])

    def test_preserve_topic_and_skip_non_software_questions(self):
        q = "Find primary papers that ran experiments using Orchard Agent from Example Labs. Cite the original source."
        r = Engine().research(q, dry_run=True)
        self.assertEqual(r["plan"]["search_query"], '"Orchard Agent"')
        q = "Какие работы использовали фреймворк Orchard Agent? Объясни, что с его помощью проверяли."
        self.assertEqual(Engine().research(q, dry_run=True)["plan"]["search_query"], '"Orchard Agent"')
        q = "Which studies used the Orchard Agent framework for lake sediments?"
        r = Engine().research(q, query_en="Orchard Agent", dry_run=True)
        self.assertEqual(r["plan"]["search_query"], '"Orchard Agent" lake sediments')
        for q in ["Which studies used New York schools to study agent outcomes?",
                  "Which studies used “heart rate” to assess exercise?", "What studies used HbA1c to predict diabetes?",
                  "Which studies used SunScope and MoonScope?", "Which papers used the frameworks “Orchard” and “Beach”?"]:
            with self.subTest(q=q):
                self.assertNotIn("framework_phrase", Engine().research(q, dry_run=True)["plan"])

    def test_framework_delivery_ranks_actual_use_and_preserves_exact_location(self):
        from sprut_search.brief import brief_report

        feed = self.feed([
            ("Software background", "Previous studies used BrightScope to examine lakes.", "A. Author"),
            ("Planned study", "We intend to use BrightScope to examine lakes.", "B. Author"),
            ("Negative study", "We did not use BrightScope to examine lakes.", "C. Author"),
            ("Source comparison", "We compared the source code of BrightScope.", "D. Author"),
            ("Measurements", "BrightScope is an open-source simulator. We ran simulations using BrightScope to study lake currents.", "E. Author"),
        ])
        q = "Which studies used the BrightScope simulator?"
        with patch("sprut_search.source_http.fetch", return_value=feed) as get:
            run = Engine().research(q, limit=1)
            bibliography = Engine().search(q, limit=1)
        self.assertEqual(get.call_count, 2)
        brief = brief_report(run)
        self.assertEqual(brief["status"], "partial")
        self.assertEqual((run["claims"], run["evidence"], brief["findings"]), ([], [], []))
        lead, = brief["manual_review"]
        self.assertEqual(lead["text"], "We ran simulations using BrightScope to study lake currents.")
        self.assertEqual((lead["reading_hint"], lead["locator"]), ("check_reported_use", "abstract/sentence[2]"))
        self.assertEqual(lead["url"], "https://arxiv.org/abs/2211.10004v2")
        self.assertEqual(lead["attribution"], "E. Author")
        self.assertEqual(brief["first_check"], run["answer_context"]["first_check"])
        self.assertEqual(brief["first_check"]["title"], "Measurements")
        for key in ("record_id", "url", "locator", "section", "read_scope"):
            self.assertEqual(lead[key], brief["first_check"][key])
        self.assertEqual(bibliography["records"][0]["title"], "Software background")
        self.assertIn("state what remains open", brief["next_check"])

    def test_framework_alternatives_remain_available_for_manual_review(self):
        from sprut_search.brief import brief_report

        works = [
            ("Mention", "We introduce BrightScope as a tool for lake simulations.", "A. Author"),
            ("Potential use", "Future studies could use BrightScope for lake sediments.", "B. Author"),
            ("Negative use", "We never used BrightScope when testing lake sediments.", "C. Author"),
            ("Positive use", "Our benchmark contains 600 tasks run on two frameworks, BrightScope and StoneScope.", "D. Author"),
        ]
        q = "Which studies used the BrightScope framework?"
        for include_positive in (False, True):
            with self.subTest(include_positive=include_positive), patch(
                    "sprut_search.source_http.fetch", return_value=self.feed(works if include_positive else works[:-1])):
                b = brief_report(Engine().research(q))
            self.assertEqual(len(b["manual_review"]), 4 if include_positive else 3)
            self.assertEqual("first_check" in b, include_positive)
            self.assertEqual(b["findings"], [])
            if include_positive:
                self.assertIn("600 tasks", b["manual_review"][0]["text"])
            self.assertTrue(all("reading_hint" not in lead for lead in b["manual_review"][-3:]))

    def test_framework_review_skips_author_warnings_and_withdrawal(self):
        from sprut_search.brief import brief_report
        from sprut_search.sources import search

        feed = self.feed([
            ("Warning", "We ran simulations in BrightScope.", "A. Author"),
            ("Withdrawn", "We ran simulations in BrightScope.", "B. Author"),
            ("Retained", "We ran simulations in BrightScope.", "C. Author"),
        ], {
            0: "A critical error in the methodology. The evaluation was invalid.",
            1: "This preprint has been withdrawn by the authors.",
            2: "The revision corrects typographical errors in the discussion.",
        })
        with patch("sprut_search.source_http.fetch", return_value=feed):
            upstream = search("arxiv", '"BrightScope"', kind="publication")
            b = brief_report(Engine().research("Which studies used the BrightScope simulator?"))
        self.assertEqual([r["integrity"] for r in upstream], ["expression_of_concern", "withdrawn", "unknown"])
        self.assertFalse(any("abstract_match" in r for r in upstream[:2]))
        self.assertEqual([r["title"] for r in b["sources"]], ["Retained"])
        self.assertEqual(b["first_check"]["title"], "Retained")

    def test_count_and_citation_requests_do_not_filter_framework_results(self):
        cases = [
            ("Найди один научный препринт, где авторы действительно запускали BrightScope в эксперименте. "
             "Что они проверяли и в каком месте работы это сказано?", None, []),
            ("Приведи один пример научной работы, в которой авторы применили библиотеку BrightScope. "
             "Что они с ней рассчитали и где в самой статье описано её использование?", None, []),
            ("Найди одну научную работу, где авторы использовали симулятор SUMO для проверки управления светофорами. "
             "Объясни, какую роль он играл в эксперименте, и укажи конкретное место в статье.",
             "SUMO traffic signal", ["traffic", "signal"]),
            ("Find one study where authors used the BrightScope simulator for lakes. What did they test with it?",
             None, ["lakes"]),
            ("Find one paper that used BrightScope to examine lakes rather than rivers.", None, ["lakes"]),
        ]
        for q, hint, expected in cases:
            with self.subTest(q=q):
                plan = Engine().research(q, query_en=hint, dry_run=True)["plan"]
                self.assertEqual(plan["framework_terms"], expected)
        self.assertNotIn("framework_phrase",
                         Engine().research("Which papers used a simulator for signals?", dry_run=True)["plan"])

    def test_bibliographic_fallback_on_arxiv_error_and_primary_source_gap(self):
        from sprut_search.sources import SourceError
        from sprut_search.source_fields import _base

        def provider(index, query, limit, kind):
            if index == "arxiv":
                raise SourceError(index, "unavailable")
            if index == "crossref":
                def study(i, name):
                    record = _base(index, name, "10.1000/" + str(i), None, "https://doi.org/10.1000/" + str(i))
                    return dict(record, kind="publication")
                return [study(1, "Cloudy skies"), study(2, "Lake sediments in Orchard-Agent"), study(3, "Measuring air in Orchard Agent")]
            return []
        q = "Which papers used the Orchard Agent framework for lake sediments?"
        with patch("sprut_search.sources.search", side_effect=provider):
            r = Engine().research(q)
        self.assertEqual(r["status"], "partial")
        self.assertEqual([p["provider"] for p in r["coverage"]], ["arxiv", "crossref", "europe_pmc"])
        self.assertEqual([row["title"] for row in r["records"]], ["Lake sediments in Orchard-Agent"])
        self.assertEqual((r["claims"], r["review_passages"]), ([], []))
        self.assertIn("passage", r["passage_gap"])

    def test_no_result_with_untranslated_subject_explains_next_query_and_privacy(self):
        q = "В каких работах использовали инструмент BrightScope для изучения озёр?"
        with patch("sprut_search.sources.search", return_value=[]):
            r = Engine().research(q)
        self.assertEqual(r["status"], "empty")
        self.assertIn("озёр", r["plan"]["framework_terms"])
        self.assertTrue(any("query_en" in gap for gap in r["gaps"]))
        with patch("sprut_search.source_http.fetch") as get:
            self.assertEqual(Engine("offline").research(q)["http_requests"], 0)
            self.assertEqual(Engine().research("Confidential: " + q)["status"], "needs_clarification")
            get.assert_not_called()

    def test_noisy_agent_hint_with_same_repository_preserves_subject_qualifiers(self):
        q = "В каких работах авторы использовали Example Labs Orchard Agent в экспериментах?"
        hint = "Example Labs Orchard Agent examplelabs/orchard-agent framework harness experiments arXiv methods evaluation"
        feed = self.feed([("Lake beds", "We used Orchard-Agent to study lake sediments.", "A. Author")])
        with patch("sprut_search.source_http.fetch", return_value=feed) as get:
            run = Engine().research(q, query_en=hint + " lake sediments")
        self.assertEqual(get.call_count, 1)
        self.assertEqual(run["plan"]["search_query"], '"Orchard Agent" lake sediments')
        self.assertEqual(run["plan"]["framework_hint_note"], "normalized_search_hint")
        self.assertEqual((run["status"], len(run["review_passages"])), ("partial", 1))

        def terms(question, query):
            return Engine().research(question, query_en=query, dry_run=True)["plan"]["framework_terms"]
        self.assertEqual(terms(q, hint), [])
        self.assertEqual(terms(q, "Orchard Agent memory skills"), ["memory", "skills"])
        self.assertIn("harness", terms(q, "Orchard Agent harness design"))
        for qualifier in ("numerical", "mixed"):
            self.assertEqual(terms(q, "Orchard Agent arXiv " + qualifier + " methods"), [qualifier, "methods"])
        self.assertIn("methods", terms("Which studies used Orchard Agent to compare forecasting methods?", "Orchard Agent"))
        self.assertIn("anotherlab", terms(q, "anotherlab/orchard-agent"))

    def test_distinct_ids_in_framework_hint_return_repair_guidance_before_http(self):
        q = "Which studies used the Orchard Agent framework?"
        with patch("sprut_search.source_http.fetch") as get:
            for hint in ["Compare Cold Sky arXiv:2301.11001 and Hot Air arXiv:2305.18002",
                         "Orchard Agent 10.1234/sample and arXiv:2304.11004"]:
                r = Engine().research(q, query_en=hint)
                self.assertEqual(r["status"], "invalid_input")
                self.assertTrue(all(not c["called"] for c in r["coverage"]))
                self.assertIn("separately by ID", r["gaps"][0])
            for hint in ["Orchard Agent 10.48550/arXiv.2304.11004",
                         "Orchard Agent 10.48550/arXiv.2304.11004 arXiv:2304.11004",
                         "Orchard Agent 1204.1101 and 1205.1102"]:
                r = Engine().research(q, query_en=hint, dry_run=True)
                self.assertEqual(r["status"], "ok")
            get.assert_not_called()

    def test_empty_hint_can_recover_once_with_labelled_manual_leads(self):
        from sprut_search import sources
        from sprut_search.brief import brief_report
        real_search = sources.search
        for name, terms in [("Orchard Agent", "violet archival curves"), ("DeltaScope", "alpine rhythm")]:
            q = f"Which studies actually used the {name} framework?"
            hint = name + " " + terms
            feed = self.feed([("An independent experiment", f"We used {name} in our experiments.", "A. Author")])

            def service(provider, query, limit, kind):
                if provider == "arxiv" and query == f'"{name}"':
                    return real_search(provider, query, limit, kind)
                return []

            with self.subTest(name=name), patch("sprut_search.source_http.fetch", return_value=feed), \
                    patch("sprut_search.sources.search", side_effect=service) as search:
                report = Engine().research(q, query_en=hint)
            self.assertEqual([c.args[0] for c in search.call_args_list], ["arxiv", "crossref", "europe_pmc", "arxiv"])
            self.assertEqual(report["status"], "partial")
            brief = brief_report(report)
            self.assertEqual(report["framework_name_fallback"], brief["framework_name_fallback"])
            marker = brief["framework_name_fallback"]
            self.assertEqual((marker["strict_query"], marker["query"], marker["unverified_terms"]),
                             (f'"{name}" ' + terms, f'"{name}"', terms.split()))
            self.assertEqual([(r["operation"], r["status"]) for r in marker["coverage"]],
                             [("search", "empty"), ("search", "empty"), ("search", "empty"), ("search_original_name", "ok")])
            self.assertEqual((brief["findings"], report["claims"], report["evidence"]), ([], [], []))
            self.assertIn(hint, " ".join(brief["gaps"]))
            self.assertEqual(brief["manual_review"][0]["locator"], "abstract/sentence[1]")

    def test_name_only_recovery_requires_no_other_condition_in_the_original(self):
        cases = [
            ("Which studies used the Orchard Agent framework to check unfamiliar pelagic phases?", "Orchard Agent haloes"),
            ("Which studies used Orchard Agent rather than radio sources?", "Orchard Agent haloes"),
            ("Which studies used the Orchard Agent framework for Cancer Research?", "Orchard Agent haloes"),
            ("Which studies used Orchard Agent, excluding reviews?", "Orchard Agent haloes"),
            ("Which studies used Orchard Agent with DeltaScope?", "Orchard Agent haloes"),
            ("Which studies used Orchard Agent? Give sources for lake deposits.", "Orchard Agent haloes"),
            ("Which recent studies used Orchard Agent?", "Orchard Agent haloes"),
            ("Which studies published since 2021 used Orchard Agent?", "Orchard Agent haloes"),
            ("В каких работах использовали Orchard Agent для пузырьков?", "Orchard Agent haloes"),
            ("В каких работах использовали Orchard Agent, а не озёрные измерения?", "Orchard Agent haloes"),
            ("Какие работы применяли Orchard Agent и DeltaScope?", "Orchard Agent haloes"),
            ("Which studies used Orchard Agent?", "Orchard Agent"),
        ]
        for q, hint in cases:
            with self.subTest(q=q), patch("sprut_search.sources.search", return_value=[]) as search:
                r = Engine().research(q, query_en=hint)
                self.assertNotIn("framework_name_fallback", r)
                self.assertLessEqual(sum(c.args[0] == "arxiv" for c in search.call_args_list), 1)
        q = "Which studies used Orchard Agent?"
        with patch("sprut_search.sources.search", return_value=[]) as search:
            Engine().search(q, query_en="Orchard Agent haloes")
            self.assertEqual(sum(c.args[0] == "arxiv" for c in search.call_args_list), 1)
        with patch("sprut_search.sources.search") as search:
            self.assertNotIn("framework_name_fallback", Engine("offline").research(q, query_en="Orchard Agent haloes"))
            search.assert_not_called()

    def test_name_only_recovery_skips_failures_exhausted_budget_and_qualified_cards(self):
        from sprut_search.source_fields import _base
        from sprut_search.source_http import MAX_RUN_ATTEMPTS, SourceError
        q = "Which studies used the Orchard Agent framework?"
        hint = "Orchard Agent lake deposits"
        for mode in ("arxiv_error", "crossref_error", "budget", "strict_card", "deadline"):
            def service(provider, query, limit, kind):
                if mode == provider + "_error":
                    raise SourceError(provider, "unavailable")
                if mode == "strict_card" and provider == "crossref":
                    record = _base(provider, "Lake deposits in Orchard-Agent", "10.1000/one", None, "https://doi.org/10.1000/one")
                    return [dict(record, kind="publication")]
                return []
            from time import monotonic
            deadline = monotonic() - 1 if mode == "deadline" else monotonic() + 10
            with self.subTest(mode=mode), patch("sprut_search.sources.search", side_effect=service) as search, \
                    patch("sprut_search.engine.attempts", return_value=MAX_RUN_ATTEMPTS if mode == "budget" else 0), \
                    patch("sprut_search.engine.run_deadline", return_value=deadline):
                r = Engine().research(q, query_en=hint)
                self.assertNotIn("framework_name_fallback", r)
                self.assertLessEqual(sum(c.args[0] == "arxiv" for c in search.call_args_list), 1)
                if mode == "strict_card":
                    self.assertEqual(r["records"][0]["doi"], "10.1000/one")


    def test_empty_or_unavailable_name_search_does_not_promise_any_leads(self):
        from sprut_search.brief import brief_report
        from sprut_search.source_http import SourceError
        q = "Which papers used the DeltaScope framework?"
        for unavailable in (False, True):
            def service(provider, query, limit, kind):
                if unavailable and query == '"DeltaScope"':
                    raise SourceError(provider, "unavailable")
                return []
            with self.subTest(unavailable=unavailable), patch("sprut_search.sources.search", side_effect=service):
                brief = brief_report(Engine().research(q, query_en="DeltaScope kelp beds"))
                marker = brief["framework_name_fallback"]
                self.assertEqual(marker["coverage"][-1]["status"], "source_error" if unavailable else "empty")
                self.assertFalse(brief["sources"])
                self.assertIn("could not be completed" if unavailable else "no eligible records", " ".join(brief["gaps"]))
