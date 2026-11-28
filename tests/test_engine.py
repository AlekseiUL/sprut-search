"""Integration tests with authored records. Any unintended network request fails."""
import csv
import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sprut_search.engine import Engine
from sprut_search.records import reconcile, parse_id
from sprut_search.report import export_run, markdown
from sprut_search.sources import SourceError

DOI = "10.9999/synthetic"
QUESTION = "Что означает F1 в принципах FAIR?"
ROW = dict(provider="crossref", title="FAIR principles for synthetic research records",
           doi=DOI, pmid="92345", kind="publication", year=2020,
           url="https://example.org/source", source_url="https://example.org/index",
           authors=["Fixture Author"], abstract="DO_NOT_FORWARD_ABSTRACT")
COPY = dict(ROW, provider="europe_pmc", pmcid="PMC92345")
PASSAGE = dict(text="F1. Data and metadata must receive a persistent and globally unique identifier.",
               locator="boxed-text#demo/p[1]", license="CC BY 4.0",
               license_url="https://creativecommons.org/licenses/by/4.0/",
               url="https://example.org/source#demo", attribution="Fixture Author",
               pmcid="PMC92345")


class Runs(unittest.TestCase):
    def setUp(self):
        guard = patch.object(socket, "getaddrinfo", side_effect=AssertionError("unexpected network"))
        guard.start()
        self.addCleanup(guard.stop)

    def test_partial_and_error_and_empty_are_distinct(self):
        engine = Engine()
        def partly(p, *args, **kwargs):
            if p == "europe_pmc":
                raise SourceError(p, "rate_limited")
            return []
        with patch("sprut_search.sources.search", side_effect=partly):
            report = engine.search("FAIR research principles")
            self.assertEqual(report["status"], "partial")
            self.assertEqual([c["status"] for c in report["coverage"]], ["empty", "source_error"])
        with patch("sprut_search.sources.search", side_effect=SourceError("test", "timeout")):
            self.assertEqual(engine.search("FAIR research principles")["status"], "source_error")
        with patch("sprut_search.sources.search", return_value=[]):
            self.assertEqual(engine.search("FAIR research principles")["status"], "empty")

    def test_verified_claim_dedup_readback_and_unknown_rights(self):
        def lookup(p, _):
            return {"crossref": [ROW], "datacite": [], "europe_pmc": [COPY]}[p]
        with patch("sprut_search.sources.resolve", side_effect=lookup), tempfile.TemporaryDirectory() as d:
            library = Path(d, "test.sqlite")
            engine = Engine(library=library)
            with patch("sprut_search.sources.read_passages", return_value=[PASSAGE]) as read:
                run = engine.research(QUESTION, identifier=DOI)
                read.assert_called_once_with("PMC92345", expected_doi=DOI)
            self.assertEqual(run["status"], "ok")
            self.assertEqual(len(run["records"]), 1)
            self.assertEqual(len(run["records"][0]["origins"]), 2)
            evidence_id = run["claims"][0]["evidence_ids"][0]
            self.assertEqual(engine.read_evidence(run["run_id"], evidence_id)["evidence"]["locator"], PASSAGE["locator"])
            self.assertEqual(Engine().read_evidence(run["run_id"], evidence_id)["status"], "not_found")
            with patch("sprut_search.sources.read_passages", side_effect=SourceError("europe_pmc", "rights_unknown")):
                limited = engine.research(QUESTION, identifier=DOI)
            self.assertEqual(engine.read_evidence(limited["run_id"], evidence_id)["status"], "not_found")
            self.assertEqual(limited["status"], "partial")
            self.assertFalse(limited["claims"])
            self.assertEqual(limited["records"][0]["read_scope"], "metadata")
            export_run(run, Path(d, "allowed"))
            export_run(limited, Path(d, "limited"))
            self.assertIn("Fixture Author", Path(d, "allowed", "report.md").read_text())
            self.assertNotIn(PASSAGE["text"], Path(d, "limited", "run.json").read_text())
            self.assertNotIn(b"DO_NOT_FORWARD_ABSTRACT", library.read_bytes())
            self.assertNotIn(PASSAGE["text"].encode(), library.read_bytes())
            for path in Path(d, "allowed").iterdir():
                self.assertNotIn("DO_NOT_FORWARD_ABSTRACT", path.read_text())
            with self.assertRaises(FileExistsError):
                export_run(run, Path(d, "allowed"))
            offline = Engine("offline", library=library).resolve("PMID:92345")
            self.assertEqual(offline["status"], "ok")
            self.assertTrue(offline["snapshot_at"])
            self.assertEqual(offline["records"][0]["record_id"], "doi:" + DOI)

    def test_no_network_before_clarification_or_dry_run(self):
        for q in ("Найди что-нибудь интересное", "Эта технология лучше?"):
            r = Engine().research(q)
            self.assertEqual(r["status"], "needs_clarification")
            self.assertFalse(r["coverage"])
        plan = Engine().search("solar energy datasets", dry_run=True)
        self.assertTrue(all(not c["called"] for c in plan["coverage"]))
        self.assertEqual(plan["plan"]["providers"], ["datacite", "zenodo"])
        self.assertEqual(Engine("offline").research(QUESTION, profile="free-only")["status"], "not_called")
        self.assertEqual(Engine("offline").research(QUESTION)["status"], "empty")
        self.assertEqual(Engine().resolve("https://other.example/somewhere")["status"], "invalid_input")

    def test_embedded_identifiers_and_multiple_sources(self):
        r = Engine().research("Что означает F1 в FAIR в статье с DOI 10.9999/synthetic?", dry_run=True)
        self.assertEqual(r["plan"]["identifier"], DOI)
        self.assertEqual(r["plan"]["fair_item"], "F1")
        r = Engine().research("Compare PMID:123 and PMC234")
        self.assertEqual(r["status"], "needs_clarification")
        self.assertFalse(r["coverage"])

    def test_open_file_access_is_not_inferred_from_a_datacite_record(self):
        row = dict(ROW, provider="datacite", kind="dataset", title="Solar energy observations",
                   open_access=None)
        with patch("sprut_search.sources.search", return_value=[row]):
            r = Engine().research("Find open solar energy datasets")
        self.assertEqual(r["status"], "partial")
        self.assertTrue(r["unverified_file_access"])
        self.assertFalse(r["claims"])

    def test_no_attempt_when_all_providers_are_cooling_down(self):
        with patch("sprut_search.sources.search", side_effect=SourceError("test", "cooldown")):
            r = Engine().search("solar radiation")
        self.assertEqual(r["status"], "not_called")
        self.assertTrue(all(not c["called"] for c in r["coverage"]))
        self.assertNotIn("sample", " ".join(r["gaps"]))

    def test_crosswalk_conflicts_keep_sources_separate(self):
        records = reconcile([(COPY, 1), (dict(COPY, pmid="123", provider="crossref"), 2)])
        self.assertEqual(len({r["record_id"] for r in records}), 2)
        self.assertTrue(all(r["identity_conflict"] for r in records))
        separate = reconcile([(ROW, 1), (dict(ROW, doi="10.9999/other", pmid=None), 2)])
        self.assertEqual(len(separate), 2)
        self.assertTrue(all(r["access"] == "unknown" for r in separate))
        bridged = reconcile([(dict(ROW, pmid=None), 1), (dict(COPY, doi=None), 1), (COPY, 2)])
        self.assertEqual(len(bridged), 1)

    def test_russian_education_question_builds_a_searchable_eric_query(self):
        plan = Engine().research("Найди исследования о взаимном обучении школьников", dry_run=True)["plan"]
        self.assertEqual(plan["providers"][0], "eric")
        self.assertTrue({"peer", "tutoring", "school"}.issubset(set(plan["search_query"].lower().split())))

    def test_primary_registry_routes_and_integrity(self):
        self.assertEqual(parse_id("ERIC:EJ123456"), ("eric", "EJ123456"))
        self.assertEqual(Engine().search("peer tutoring at school", dry_run=True)["plan"]["providers"][0], "eric")
        self.assertNotIn("eric", Engine().search("solid state batteries", dry_run=True)["plan"]["providers"])
        with patch("sprut_search.sources.resolve", return_value=[dict(COPY, integrity="retracted")]):
            result = Engine().research(QUESTION, identifier=DOI)
        self.assertEqual(result["status"], "partial")
        self.assertFalse(result["evidence"])

    def test_manual_sources_are_not_observations(self):
        plan = Engine().search("machine learning datasets", dry_run=True)
        self.assertEqual(plan["additional_sources"][0]["name"], "OpenML")
        self.assertFalse(plan["additional_sources"][0]["called"])
        self.assertNotIn("OpenML", [r["provider"] for r in plan["coverage"]])

    def test_csv_preserves_facts_and_neutralizes_formula_titles(self):
        with patch("sprut_search.sources.resolve", return_value=[dict(ROW, title="=1+1")]):
            run = Engine().resolve(DOI)
        with tempfile.TemporaryDirectory() as tmp:
            export_run(run, Path(tmp, "r"))
            with Path(tmp, "r", "sources.csv").open() as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row["title"], "'=1+1")
            self.assertEqual(json.loads(row["origins"])[0]["provider"], "crossref")
            self.assertTrue(markdown(run))
