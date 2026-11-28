"""Offline adapter contracts; all source payloads in these tests are invented."""
import json
import unittest
from unittest.mock import Mock, patch

from sprut_search import catalog_literature as literature
from sprut_search.catalog import lookup
from sprut_search.source_http import SourceError


def response(payload):
    return Mock(return_value=json.dumps(payload).encode())


def execute(source, operation, value, callback):
    return literature.execute(source, operation, value, 2, callback)


def oai(body, grant="by"):
    return f'''<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><GetRecord><record>
    <header><identifier>oai:pubmedcentral.nih.gov:42</identifier></header><metadata>
    <article xmlns="https://jats.nlm.nih.gov/ns/archiving/1.4/" xmlns:xlink="http://www.w3.org/1999/xlink">
    <front><article-meta><article-id pub-id-type="pmcid">PMC42</article-id>
    <title-group><article-title>A sample on cataloguing books</article-title></title-group>
    <contrib-group><contrib contrib-type="author"><name><surname>Example</surname></name></contrib></contrib-group>
    <permissions><license xlink:href="https://creativecommons.org/licenses/{grant}/4.0/"/></permissions>
    </article-meta></front><body><sec id="results"><title>Results</title><p>{body}</p></sec></body>
    </article></metadata></record></GetRecord></OAI-PMH>'''.encode()


class LiteratureTests(unittest.TestCase):
    def test_registry_and_default_coverage(self):
        self.assertEqual(len(literature.ENTRIES), 17)
        for name, e in literature.ENTRIES.items():
            self.assertIn(name, literature.BASES)
            for op in e["operations"].values():
                for key in ("example", "fields", "evidence", "checked_at", "identifiers", "access", "reuse", "docs_url"):
                    self.assertTrue(op[key])

    def test_offline_and_blocked_methods_do_not_call_the_network(self):
        with patch("sprut_search.source_http.fetch") as fetch:
            self.assertEqual(lookup("zenodo", "search", "catalogs", profile="offline")["status"], "not_called")
            self.assertEqual(lookup("semantic_scholar", "search", "catalogs")["status"], "not_called")
            with patch.dict("os.environ", {"SPRUT_UNPAYWALL_EMAIL": ""}):
                self.assertEqual(lookup("unpaywall", "resolve", "10.12345/shelf")["status"], "not_called")
            fetch.assert_not_called()

    def test_absent_records_and_provider_limits_remain_distinct_for_each_verified_operation(self):
        with patch("sprut_search.catalog_literature_indexes.time.sleep"):
            for source, e in literature.ENTRIES.items():
                for op, spec in e["operations"].items():
                    if spec["status"] != "verified_default":
                        continue
                    with self.subTest(source=source, operation=op):
                        with patch("sprut_search.source_http.fetch", return_value=None):
                            r = lookup(source, op, spec["example"], limit=1)
                            self.assertEqual(r["status"], "empty")
                        with patch("sprut_search.source_http.fetch", side_effect=SourceError(source, "rate_limited")):
                            r = lookup(source, op, spec["example"], limit=1)
                            self.assertEqual(r["status"], "source_error")
                            self.assertEqual(r["coverage"][0]["reason"], "rate_limited")

    def test_ncbi_summaries_expose_crosswalk_but_never_authors_or_abstracts(self):
        row = dict(uid="42", title="Library shelves", pubdate="2020 Mar 1", abstract="HIDDEN",
                   articleids=[dict(idtype="pubmed", value="42"),dict(idtype="pmc",value="PMC52")])
        with patch("sprut_search.catalog_literature_indexes.time.sleep"):
            out = execute("pubmed", "resolve", "42", response({"result":{"42":row}}))
        self.assertEqual((out[0]["pmid"], out[0]["pmcid"]),("42","PMC52"))
        self.assertNotIn("HIDDEN", repr(out))

    def test_pmc_exact_passage_with_article_identity_and_rights(self):
        locator = "PMC42#sec#results/p[1]"
        raw = oai("The team catalogued forty illustrated volumes.")
        get = Mock(return_value=raw)
        hit = execute("pmc","passage",locator,get)[0]
        self.assertEqual(hit["text"],"The team catalogued forty illustrated volumes.")
        self.assertIn("#results",hit["url"])
        self.assertIn("Example",hit["attribution"])
        self.assertEqual(hit["license_url"],"https://creativecommons.org/licenses/by/4.0/")
        self.assertEqual(execute("pmc","passage",locator+"9",get),[])
        with self.assertRaises(SourceError):
            execute("pmc","passage",locator,Mock(return_value=oai("SAMPLE RESTRICTED",grant="by-nc")))
        with self.assertRaises(SourceError):
            execute("pmc","passage",locator,Mock(return_value=raw.replace(b">PMC42<",b">PMC80<")))

    def test_exact_resolution_checks_requested_identifiers(self):
        self.assertEqual(execute("zenodo","resolve","3",response({"id":4})),[])
        self.assertEqual(execute("doaj","resolve","1"*32,response({"id":"2"*32})),[])
        self.assertEqual(execute("openalex","resolve","W6",response({"id":"https://openalex.org/W7"})),[])
        self.assertEqual(execute("biorxiv","resolve","10.12345/sample",
                         response({"collection":[{"doi":"10.12345/sample","server":"medRxiv"}]})),[])
        self.assertEqual(execute("openalex","resolve","10.12345/sample",
                         response({"id":"https://openalex.org/W8","doi":"10.12345/other"})),[])

    def test_zenodo_concept_and_release_are_separate_and_files_are_omitted(self):
        r = {"id":43,"conceptdoi":"10.12345/work","doi":"10.12345/v2","metadata":{"title":"Volume set",
             "resource_type":{"type":"dataset"},"version":"2"},"files":[{"key":"PRIVATE.FILE"}]}
        hit = execute("zenodo","resolve","43",response(r))[0]
        self.assertEqual((hit["version_doi"],hit["concept_doi"]),("10.12345/v2","10.12345/work"))
        self.assertNotIn("PRIVATE.FILE",repr(hit))

    def test_graph_merged_object_does_not_assign_an_arbitrary_version_doi(self):
        r = {"id":"merged","mainTitle":"Catalogue revisions","type":"dataset",
             "pids":[{"scheme":"doi","value":"10.12345/a"},{"scheme":"doi","value":"10.12345/b"}]}
        get = response({"results":[r]})
        self.assertNotIn("doi",execute("openaire","search","catalogue",get)[0])
        self.assertEqual(execute("openaire","resolve","10.12345/b",get)[0]["doi"],"10.12345/b")
        self.assertEqual(execute("openaire","resolve","10.12345/c",get),[])

    def test_software_entries_do_not_fetch_assets_or_interpret_private_projects(self):
        self.assertEqual(execute("github","resolve","sample/entry",
                         response({"full_name":"sample/entry","private":True})),[])
        tag = {"tag_name":"vA","html_url":"https://github.com/sample/entry/releases/tag/va","draft":False}
        self.assertEqual(execute("github","latest_release","sample/entry",response(tag)),[])
        v = "a"*40
        self.assertEqual(execute("software_heritage","resolve","swh:1:dir:"+v,
                         response({"object_id":v,"object_type":"content"})),[])

    def test_same_doi_in_multiple_indexes_is_not_a_new_primary_study(self):
        a = execute("openalex","resolve","10.12345/library",response({"id":"https://openalex.org/W13",
                    "doi":"10.12345/library","title":"Library catalogues"}))[0]
        with patch("sprut_search.catalog_literature_indexes.time.sleep"):
            b = execute("pubmed","resolve","13",response({"result":{"13":{"uid":"13","title":"Library catalogues",
                        "articleids":[{"idtype":"doi","value":"10.12345/library"}]}}}))[0]
        self.assertEqual(a["doi"],b["doi"])

    def test_contact_only_sent_to_unpaywall_and_never_stored_in_normalized_record(self):
        get = response(dict(doi="10.12345/library", title="Library study", oa_status="gold",
                            best_oa_location={"url_for_landing_page":"https://library.example/work"}))
        with patch.dict("os.environ",{"SPRUT_UNPAYWALL_EMAIL":"owner@example.test"}):
            record = execute("unpaywall","resolve","10.12345/library",get)[0]
        self.assertIn("email=owner%40example.test",get.call_args.args[0])
        self.assertEqual(record["url"],"https://library.example/work")
        self.assertNotIn("owner",repr(record))

    def test_reference_must_be_on_correct_end_of_citation(self):
        edge = {"cited":"doi:10.12345/book", "citing":"doi:10.12345/other","oci":"888-999"}
        self.assertEqual(execute("opencitations","references","10.12345/book",response([edge])),[])
        self.assertEqual(execute("opencitations","citations","10.12345/book",response([edge]))[0]["id"],"888-999")

    def test_bad_identifiers_rejected_before_network(self):
        get = Mock(side_effect=AssertionError("unexpected network call"))
        for source, op, v in [("github","latest_release","../../secrets"),("pmc","passage","PMC12"),
                              ("biorxiv","resolve","10.12345/x/../path"),("arxiv","resolve","https://example.org"),
                              ("re3data","resolve","Zenodo")]:
            with self.subTest(source=source), self.assertRaises(ValueError):
                execute(source,op,v,get)
        get.assert_not_called()
