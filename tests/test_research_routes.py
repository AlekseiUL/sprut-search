"""Paired publication searches and exact named USGS observations through the public engine."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from sprut_search import catalog_routing, research_routes
from sprut_search.engine import Engine
from sprut_search.report import markdown

EVENT = "Во сколько UTC и с какой магнитудой произошло землетрясение Мауле в Чили 27 февраля 2010 года? Нужна запись USGS."
PAIR = "What did the original study by Avery and Green report? Did the direct replication by Cooper agree?"
ORIG = "10.1234/first"
COPY = "10.1234/second"


def quake(place, event_id, stamp=1267252451530):
    return {"id": event_id, "properties": {
        "title": "M 5.0 - " + place, "place": place, "mag": 5, "magType": "mww",
        "time": stamp, "url": "https://earthquake.usgs.gov/earthquakes/eventpage/" + event_id}}


def paper(doi, title, authors, year, *, refs=(), **extra):
    return {"DOI": doi, "type": "journal-article", "title": [title],
            "author": [{"family": name} for name in authors], "published": {"date-parts": [[year]]},
            "reference": [{"DOI": ref} for ref in refs], **extra}


def feed(items):
    return {"message": {"items": items}}


class NaturalEvents(unittest.TestCase):
    def test_utc_day_and_complete_place_identify_one_row(self):
        rows = [quake("Another town, Chile", "nc1"), quake("2010 Maule, Chile Earthquake", "us101")]
        for q in [EVENT, "What was the USGS magnitude of the Maule earthquake in Chile on 2010-02-27?"]:
            with self.subTest(q=q), patch("sprut_search.source_http.fetch", return_value=json.dumps({"features": rows}).encode()) as get:
                report = Engine().research(q, limit=1)
                self.assertEqual(report["status"], "ok", report)
                self.assertEqual([r["id"] for r in report["records"]], ["us101"])
                params = parse_qs(urlsplit(get.call_args.args[1]).query)
                self.assertEqual(params["starttime"], ["2010-02-27"])
                self.assertNotIn("minmagnitude", params)
                self.assertNotIn("Чили", get.call_args.args[1])

    def test_two_locations_or_incomplete_page_do_not_pick_first(self):
        first = quake("Maule, Chile", "nc1")
        other = quake("near Maule, Chile", "nc2")
        for rows in [[first, other], [first] * 1501]:
            with self.subTest(n=len(rows)), patch("sprut_search.source_http.fetch", return_value=json.dumps({"features": rows}).encode()):
                result = Engine().research(EVENT, limit=1)
                self.assertEqual(result["status"], "needs_clarification", result)
                self.assertTrue(result["clarification"])
                self.assertFalse(result["records"])

    def test_missing_geography_or_day_and_scientific_intent(self):
        for q in ("What time was the USGS earthquake in Peru?", "What was the USGS earthquake magnitude on 2020-01-01?"):
            with self.subTest(q=q), patch("sprut_search.source_http.fetch") as get:
                self.assertEqual(Engine().research(q)["status"], "needs_clarification")
                get.assert_not_called()
        self.assertIsNone(catalog_routing.route("What did studies find about USGS earthquake magnitude and damage in Chile on 2010-02-27?"))
        with patch("sprut_search.source_http.fetch") as get:
            self.assertEqual(Engine("offline").research(EVENT)["http_requests"], 0)
            self.assertEqual(Engine().research(EVENT, dry_run=True)["plan"]["providers"], ["usgs"])
            get.assert_not_called()


class PairedSearch(unittest.TestCase):
    def setUp(self):
        self.original = paper(ORIG, "Different note-taking conditions in students", ["Avery", "Green"], 2014,
                              **{"updated-by": [{"DOI": "10.1234/correction", "type": "correction"}]})
        self.replica = paper(COPY, "A direct replication of Avery and Green’s (2014) Study 1", ["Cooper"], 2018,
                             refs=[ORIG])

    def test_one_record_per_role_notices_and_link_survive_online_and_offline(self):
        neighbor = paper("10.1234/neighbor", "Another experiment", ["Avery", "Green"], 2014)
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "library.sqlite"
            with patch("sprut_search.sources.fetch_json", side_effect=[feed([self.replica]), feed([neighbor, self.original])]) as get:
                result = Engine(library=db).research(PAIR)
                self.assertEqual(get.call_count, 2)
                self.assertIn("query.author=cooper", get.call_args_list[0].args[1])
                self.assertIn("2014", get.call_args_list[1].args[1])
            self.assertEqual(result["status"], "partial")
            self.assertEqual(result["study_pair"]["relationship"], "replication_title_and_cited_doi")
            self.assertEqual(result["study_pair"]["original"], "doi:" + ORIG)
            self.assertEqual(result["study_pair"]["replication"], "doi:" + COPY)
            self.assertEqual(result["records"][0]["integrity"], "corrected")
            self.assertFalse(result["claims"])
            self.assertIn("Original and replication", markdown(result))
            self.assertIn("Publisher notice", markdown(result))
            with patch("sprut_search.sources.fetch_json") as get:
                reply = Engine("offline", library=db).search(PAIR)
                self.assertEqual(reply["study_pair"], result["study_pair"])
                self.assertEqual(reply["http_requests"], 0)
                get.assert_not_called()

    def test_citation_alone_and_unrelated_notice_cannot_qualify_a_replication(self):
        unrelated = paper(COPY, "Replication of a different intervention", ["Cooper"], 2019, refs=[ORIG])
        notice = paper("10.1234/notice", "Corrigendum: Direct replication", ["Cooper"], 2019)
        with patch("sprut_search.sources.fetch_json", side_effect=[feed([unrelated, notice]), feed([self.original])]):
            r = Engine().search(PAIR)
            self.assertEqual(r["status"], "partial")
            self.assertNotIn("relationship", r["study_pair"])
            self.assertEqual(len(r["records"]), 2)

    def test_ambiguous_origins_and_nontarget_questions(self):
        neighbor = paper("10.1234/third", "Second original", ["Avery", "Green"], 2014)
        with patch("sprut_search.sources.fetch_json", side_effect=[feed([]), feed([self.original, neighbor])]):
            r = Engine().research(PAIR)
            self.assertEqual(r["status"], "needs_clarification")
            self.assertFalse(r["claims"])
            self.assertNotIn("original", r["study_pair"])
        self.assertIsNone(research_routes.replication_plan("What does the original research show about DNA replication?"))
        with patch("sprut_search.sources.fetch_json") as get:
            self.assertEqual(Engine().research("Compare the original study and its replication.")["status"], "needs_clarification")
            self.assertIn("Crossref".casefold(), markdown(Engine().research(PAIR, dry_run=True)).casefold())
            self.assertEqual(Engine().research("Confidential: " + PAIR)["status"], "needs_clarification")
            get.assert_not_called()

    def test_replication_of_an_identified_work_without_another_name(self):
        q = "Найди прямую репликацию работы DOI:" + ORIG
        with patch("sprut_search.sources.fetch_json", side_effect=[{"message": self.original}, feed([self.replica])]):
            r = Engine().search(q)
            self.assertEqual((r["status"], r["study_pair"]["replication"]), ("ok", "doi:" + COPY))
        other = paper(COPY, "Direct replication of another study", ["Cooper"], 2019, refs=[ORIG])
        with patch("sprut_search.sources.fetch_json", side_effect=[{"message": self.original}, feed([other])]):
            r = Engine().search(q)
            self.assertNotIn("replication", r["study_pair"])
        self.assertIsNone(research_routes.replication_plan("How does database replication work?"))

    def test_two_explicit_identifiers_in_reversed_role_order(self):
        q = f"Compare the replication DOI:{COPY} and the original study DOI:{ORIG}."
        with patch("sprut_search.sources.fetch_json", side_effect=[{"message": self.replica}, {"message": self.original}]) as get:
            r = Engine().search(q)
            self.assertEqual(r["status"], "ok", r)
            self.assertEqual([args.args[1].split("/works/")[1] for args in get.call_args_list], [COPY, ORIG])
            self.assertEqual(r["study_pair"]["original"], "doi:" + ORIG)
