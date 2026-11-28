import json
import unittest
from unittest.mock import Mock, patch

from sprut_search import catalog, catalog_life as life
from sprut_search.source_http import SourceError


def run(source, data, value=None, limit=3):
    spec = life.SPECS[source]
    raw = data.encode() if isinstance(data, str) else json.dumps(data).encode()
    return life.execute(source, spec["operation"], spec["example"] if value is None else value,
                        limit, Mock(return_value=raw))


class LifeCatalogTests(unittest.TestCase):
    def test_false_release_is_rejected_for_every_active_source(self):
        for source in life.SPECS:
            with self.subTest(source=source), self.assertRaises(SourceError):
                run(source, {"title": "Pretend release", "version": 42})

    def test_unrecognized_inputs_make_no_network_calls(self):
        for source, spec in life.SPECS.items():
            get = Mock()
            with self.subTest(source=source), self.assertRaises(ValueError):
                life.execute(source, spec["operation"], "https://example.org/private", 3, get)
            get.assert_not_called()

    def test_offline_source_and_rights_guards(self):
        with patch("sprut_search.source_http.fetch") as network:
            for source, entry in life.ENTRIES.items():
                op = next(iter(entry["operations"]))
                spec = entry["operations"][op]
                report = catalog.lookup(source, op, spec["example"], profile="offline")
                self.assertFalse(report["coverage"][0]["called"])
                if source in life.LIMITED:
                    self.assertEqual(catalog.lookup(source, op, "current")["status"], "not_called")
            network.assert_not_called()

    def test_wrong_entrez_database_and_wrong_ebi_domain(self):
        values = {"dbname":"gene", "menuname":"Gene", "lastupdate":"2022/01/02 03:05",
                  "records":[{"secret":"ignore"}]}
        data = {"einforesult":{"dbinfo":[values]}}
        correct, = run("ncbi_gene", data)
        self.assertNotIn("records", correct)
        self.assertNotIn("version", correct)
        self.assertIn("Entrez index", correct["title"])
        with self.assertRaises(SourceError):
            run("clinvar", data)
        ebi = {"domains":[{"id":"pdbe","name":"PDBe","indexInfos":[
            {"name":"Release date","value":"Sat Sep 03 01:02:03 GMT 2022"},
            {"name":"Last modification date","value":"Thu Dec 01 01:02:03 GMT 2022"}]}]}
        row, = run("pdbe", ebi)
        self.assertIn("Dec", row["title"])
        self.assertNotIn("Sep", row["title"])
        with self.assertRaises(SourceError):
            run("intact", ebi)

    def test_archive_version_sorting_is_numeric_and_does_not_follow_links(self):
        page = '<a href="v9/">old</a><a href="v10/">new</a><a href="https://x/v99/">unrelated</a>'
        page += '<a href="v88/file.csv">a file</a><a href="v10/">duplicate</a>'
        rows = run("alphafold_db", page)
        self.assertEqual([r["version"] for r in rows], ["v10", "v9"])
        self.assertTrue(all(r["url"] == life.SPECS["alphafold_db"]["endpoint"] for r in rows))
        gnomad = {"prefixes":["release/4.1.2/","release/lr/","release/4.11/"]}
        self.assertEqual([r["version"] for r in run("gnomad", gnomad)], ["4.11", "4.1.2"])

    def test_dates_and_software_version_are_scoped_to_the_intended_material(self):
        gwas = {"data_release_date": "2023-10-01", "api_release_date": "2024-01-02", "version": "7"}
        self.assertEqual(run("gwas_catalog", gwas)[0]["version"], "2023-10-01")
        idc = {"idc_version":"v5", "api_version":"2"}
        self.assertEqual(run("imaging_data_commons", idc)[0]["version"], "v5")
        census = {"stable":"2023-10-01", "latest":"2024-01-03",
                  "2023-10-01":{"release_build":"2024-01-03"}}
        with self.assertRaises(SourceError):
            run("cellxgene_census", census)
        member = {"databases":{"pfam":{"canonical":"pfam","version":"35.0"},
                               "interpro":{"canonical":"interpro","version":"99.0"}}}
        self.assertEqual(run("pfam", member)[0]["version"], "35.0")
        github = {"tag_name":"v3.0.0", "html_url":"https://github.com/PDBeurope/SIFTS/releases/tag/v3.0.0",
                  "draft":False,"prerelease":False,"body":"discard"}
        row, = run("sifts", github)
        self.assertEqual(row["kind"], "software_release")
        self.assertNotIn("body", row)
        with self.assertRaises(SourceError):
            run("clinpgx", github)

    def test_external_registry_is_one_provider_and_exact_namespace(self):
        data = {"prefix":"interpro","name":"InterPro", "publications":[{"note":"untrusted"}]}
        row, = run("bioregistry", data)
        self.assertEqual(row["kind"], "namespace_metadata")
        self.assertEqual(row["url"], "https://bioregistry.io/registry/interpro")
        with self.assertRaises(SourceError):
            run("bioregistry", data, value="pfam")
        with self.assertRaises(SourceError):
            run("bioregistry", {**data, "deprecated":True})

    def test_bibliographic_record_is_a_fixed_deposit(self):
        data = {"id":25880521, "doi":"10.25452/figshare.plus.25880521.v1",
                "title":"DepMap 24Q2 Public", "version":1, "files":["skip"]}
        row, = run("depmap", data)
        self.assertEqual(row["doi"], data["doi"])
        self.assertNotIn("files", row)
        with self.assertRaises(SourceError):
            run("depmap", {**data,"version":2})

    def test_release_links_without_a_version_do_not_produce_a_card(self):
        with self.assertRaises(SourceError):
            run("wikipathways", '<a href="readme/">Archive</a>')
        with self.assertRaises(SourceError):
            run("human_protein_atlas", '<p>Only a reference to Protein Atlas version 26.0</p>')
        row, = run("human_protein_atlas", '<h2>Protein Atlas version 26.0</h2>')
        self.assertEqual(row["version"], "26.0")
        self.assertTrue(row["license_url"].startswith("https://creativecommons.org/"))

    def test_directory_publications_keep_bibliographic_provenance_and_valid_links(self):
        raw = {"prefix":"interpro","name":"InterPro","publications":[
            {"pubmed":"89123"},
            {"title":"Example study","doi":"10.1234/OK","year":2010,"text":"discard"},
            {"title":"Duplicate","doi":"10.1234/ok"},
            {"title":"Invalid DOI","doi":"https://example.com/A","pubmed":"12345"},
            {"title":"Unrelated path","doi":"10.1234/../other"}]}
        rows = life.execute("bioregistry", "related_publications", "interpro", 10,
                            Mock(return_value=json.dumps(raw).encode()))
        self.assertEqual([r["id"] for r in rows], ["doi:10.1234/ok", "pmid:12345"])
        self.assertTrue(rows[0]["locator"].endswith("/interpro#/publications/1"))
        self.assertEqual(rows[0]["year"], 2010)
        self.assertNotIn("text", rows[0])
        self.assertEqual(rows[1]["url"], "https://pubmed.ncbi.nlm.nih.gov/12345/")

    def test_restricted_routes_require_explicit_eligibility_and_staff_issued_keys(self):
        from sprut_search.catalog_life_optin import CONFIG
        display_token = catalog.local_display.set(True)
        self.addCleanup(catalog.local_display.reset, display_token)
        for source, spec in CONFIG.items():
            with self.subTest(source=source), patch.dict("os.environ", {}, clear=True), patch("sprut_search.source_http.fetch") as network:
                report = catalog.lookup(source, spec["operation"], spec["example"])
                self.assertEqual(report["coverage"][0]["reason"], "eligibility_required")
                self.assertFalse(report["coverage"][0]["called"])
                self.assertEqual(report["http_requests"], 0)
                network.assert_not_called()
        for source in ("gtopdb", "drugbank"):
            spec = CONFIG[source]
            with self.subTest(source=source), patch.dict("os.environ", {spec["gate"]: "1"}, clear=True), patch("sprut_search.source_http.fetch") as network:
                report = catalog.lookup(source, spec["operation"], spec["example"])
                self.assertEqual(report["coverage"][0]["reason"], "credential_required")
                network.assert_not_called()

    def test_kegg_release_fixture_and_selector_constraint(self):
        get = Mock(return_value=b"kegg             Synthetic fixture\nkegg             Release 99.2+/05-09, May 23\n"
                                b"pathway          Release 70.0\n")
        with patch.dict("os.environ", {"SPRUT_KEGG_ACADEMIC":"1"}, clear=True):
            row, = life.execute("kegg", "release", "current", 1, get)
            self.assertEqual(row["version"], "99.2+/05-09")
            self.assertEqual(row["kind"], "database_release")
            get.assert_called_once_with("https://rest.kegg.jp/info/kegg", headers={"Accept":"text/plain"})
            with self.assertRaises(ValueError):
                life.execute("kegg", "release", "pathway", 1, get)
            self.assertEqual(get.call_count, 1)
            with self.assertRaises(SourceError):
                life.execute("kegg", "release", "current", 1, Mock(return_value=b"pathway    Release 12.3"))
            with self.assertRaises(SourceError):
                life.execute("kegg", "release", "current", 1, Mock(return_value=b"kegg    Release 12.3garbage"))

    def test_scoped_free_credentials_only_reach_the_publisher_header(self):
        from sprut_search.catalog_life_optin import CONFIG
        inputs = {
            "gtopdb": ({"SPRUT_GTOPDB_API_KEY":"test-fixture"}, {"referenceId":1, "title":"Synthetic article",
                       "abstract":"unused"}, "Synthetic article", "GTP-API-Key"),
            "drugbank": ({"SPRUT_DRUGBANK_EMAIL":"fixture@example.invalid","SPRUT_DRUGBANK_PASSWORD":"test-fixture"},
                         {"releases":[{"version":"1.1.0","data":"unused"},{"version":"1.10.0"}]},
                         "DrugBank release 1.10.0", "Authorization"),
            "metabolomics_workbench": ({},{"study_id":"ST000001","study_title":"Synthetic citation",
                                      "study_summary":"unused"}, "Synthetic citation", None),
        }
        for source, (credentials, data, title, header) in inputs.items():
            spec = CONFIG[source]
            get = Mock(return_value=json.dumps(data).encode())
            with self.subTest(source=source), patch.dict("os.environ", {spec["gate"]: "1", **credentials}, clear=True):
                row, = life.execute(source, spec["operation"], spec["example"], 1, get)
                self.assertEqual(row["title"], title)
                self.assertNotIn("unused", str(row))
                self.assertNotIn("test-fixture", str(row))
                self.assertNotIn("test-fixture", get.call_args.args[0])
                if header:
                    self.assertIn(header, get.call_args.kwargs["headers"])
                with self.assertRaises(ValueError):
                    life.execute(source, spec["operation"], "../private", 1, get)
                self.assertEqual(get.call_count, 1)

    def test_disabled_ops_with_fixture_credentials_still_respect_offline_and_dry_run(self):
        env = {"SPRUT_KEGG_ACADEMIC":"1"}
        with patch.dict("os.environ", env, clear=True), patch("sprut_search.source_http.fetch") as network:
            for opts in ({"profile":"offline"}, {"dry_run":True}):
                self.assertEqual(catalog.lookup("kegg", "release", "current", **opts)["status"], "not_called")
            network.assert_not_called()
