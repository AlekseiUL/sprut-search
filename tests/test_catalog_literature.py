"""Offline adapter contracts; all source payloads in these tests are invented."""
import json
import unittest
from unittest.mock import Mock, patch

from sprut_search import catalog_literature as literature
from sprut_search import sources
from sprut_search.catalog import lookup
from sprut_search.catalog_literature_indexes import pmc_article_passages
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
    def test_search_uses_literature_catalog_without_loading_other_families(self):
        payload = {"items": [{"full_name": "sample/entry", "private": False}]}
        with patch("sprut_search.catalog.families", side_effect=AssertionError("full catalog loaded")), \
                patch("sprut_search.source_http.fetch", return_value=json.dumps(payload).encode()) as fetch:
            with self.assertRaisesRegex(SourceError, "private_input"):
                sources.search("github", "private: internal repository")
            fetch.assert_not_called()

            record, = sources.search("github", "public catalogues")
            self.assertEqual((record["native_id"], record["kind"]), ("sample/entry", "software"))
            fetch.assert_called_once()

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
        r = {"id":43,"conceptdoi":"10.12345/work","doi":"10.5281/zenodo.43","metadata":{"title":"Volume set",
             "resource_type":{"type":"dataset"},"version":"2"},"files":[{"key":"PRIVATE.FILE"}]}
        hit = execute("zenodo","resolve","43",response(r))[0]
        self.assertEqual((hit["version_doi"],hit["concept_doi"]),("10.5281/zenodo.43","10.12345/work"))
        self.assertNotIn("PRIVATE.FILE",repr(hit))

    def test_graph_merged_object_does_not_assign_an_arbitrary_version_doi(self):
        r = {"id":"merged","mainTitle":"Catalogue revisions","type":"dataset",
             "pids":[{"scheme":"doi","value":"10.12345/a"},{"scheme":"doi","value":"10.12345/b"}]}
        get = response({"results":[r]})
        self.assertNotIn("doi",execute("openaire","search","catalogue",get)[0])
        matched = execute("openaire","resolve","10.12345/b",get)[0]
        self.assertNotIn("doi", matched)
        self.assertEqual((matched["matched_doi"], matched["member_doi_count"]), ("10.12345/b", 2))
        self.assertIn({"type":"member_doi", "id":"10.12345/a"}, matched["relations"])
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
        get = Mock(return_value=(
            b"oci,citing,cited,creation,timespan,journal_sc,author_sc\r\n"
            b"888-999,omid:br/3 doi:10.12345/other,omid:br/5 doi:10.12345/book,2021-01-02,P1Y,no,no\r\n"
        ))
        self.assertEqual(execute("opencitations", "references", "10.12345/book", get), [])
        incoming = execute("opencitations", "citations", "10.12345/book", get)
        self.assertEqual(incoming[0]["id"], "888-999")
        self.assertEqual(incoming[0]["citing"], "omid:br/3 doi:10.12345/other")
        self.assertEqual(incoming[0]["cited"], "omid:br/5 doi:10.12345/book")
        self.assertTrue(get.call_args.args[0].endswith("/citations/doi:10.12345/book?format=csv"))
        self.assertEqual(get.call_args.kwargs["headers"]["Accept"], "text/csv")

    def test_citation_table_distinguishes_empty_from_invalid(self):
        variants = [(b"oci,citing,cited\r\n", "empty"), (b"<html>maintenance</html>", "source_error"),
                    (b"oci,citing,cited\r\n123-456,doi:10.12345/sample", "source_error"),
                    (b'oci,citing,cited\r\n"unterminated', "source_error")]
        for raw, expected in variants:
            with self.subTest(raw=raw), patch("sprut_search.source_http.fetch", return_value=raw):
                report = lookup("opencitations", "references", "10.12345/sample")
                self.assertEqual(report["status"], expected)
                self.assertEqual(report["records"], [])

    def test_arxiv_preprint_is_distinct_from_associated_journal_publication(self):
        raw = b'''<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
          <entry><id>http://arxiv.org/abs/2601.12345v2</id><title>Library volumes</title>
          <arxiv:doi>10.12345/journal</arxiv:doi><arxiv:journal_ref>Archives 2020</arxiv:journal_ref></entry></feed>'''
        with patch("sprut_search.catalog_literature_indexes.time.sleep"):
            hit = execute("arxiv", "resolve", "2601.12345v2", Mock(return_value=raw))[0]
            self.assertEqual(execute("arxiv", "resolve", "2601.12345v1", Mock(return_value=raw)), [])
        self.assertNotIn("doi", hit)
        self.assertEqual(hit["relations"], [dict(type="journal_version_doi", id="10.12345/journal")])
        self.assertEqual((hit["id"], hit["version"]), ("2601.12345v2", "v2"))

    def test_conflicting_ncbi_crosswalk_keeps_only_primary_and_marks_retraction(self):
        row = dict(uid="42", title="Library catalogues", pubtype=["Retracted Publication"],
                   articleids=[dict(idtype="pubmed", value="99"), dict(idtype="pmc", value="PMC52"),
                               dict(idtype="doi", value="10.12345/shelf")])
        with patch("sprut_search.catalog_literature_indexes.time.sleep"):
            card = execute("pubmed", "resolve", "42", response({"result":{"42":row}}))[0]
        self.assertEqual((card["pmid"], card["integrity"]), ("42", "retracted"))
        self.assertTrue(card["identity_conflict"])
        self.assertNotIn("doi", card)
        self.assertNotIn("pmcid", card)

    def test_pmc_donor_identifier_version_location_and_doi_agree(self):
        marker = b"<title-group>"
        raw = oai("The team catalogued forty illustrated volumes.").replace(marker,
                  b'<article-id pub-id-type="doi">10.12345/library</article-id>'
                  b'<article-id pub-id-type="pmcid-ver">PMC42.2</article-id>' + marker)
        card = pmc_article_passages("PMC42", Mock(return_value=raw), expected_doi="10.12345/library")[0]
        self.assertEqual((card["url"], card["version"]), ("https://pmc.ncbi.nlm.nih.gov/articles/PMC42/#results", "PMC42.2"))
        with self.assertRaisesRegex(SourceError, "identity_mismatch"):
            pmc_article_passages("PMC42", Mock(return_value=raw), expected_doi="10.12345/other")
        with self.assertRaisesRegex(SourceError, "identity_mismatch"):
            pmc_article_passages("PMC42", Mock(return_value=raw.replace(b"gov:42", b"gov:52")))
        with self.assertRaisesRegex(SourceError, "identity_mismatch"):
            pmc_article_passages("PMC42", Mock(return_value=raw.replace(marker,
                                 b'<article-id pub-id-type="pmcid">PMC52</article-id>'+marker)))
        self.assertEqual(pmc_article_passages("PMC42", Mock(return_value=raw.replace(b">Results<", b">Methods<"))), [])
        self.assertEqual(pmc_article_passages("PMC42", Mock(return_value=raw.replace(b"<header>", b'<header status="deleted">'))), [])
        with self.assertRaisesRegex(SourceError, "invalid_xml"):
            pmc_article_passages("PMC42", Mock(return_value=b"<OAI-PMH"))

    def test_hal_rejects_wrong_version_and_binds_journal_doi_as_a_relation(self):
        get = response({"response":{"docs":[{"halId_s":"hal-00012345", "version_i":2, "title_s":["Library thesis"],
                                            "docType_s":"THESE", "doiId_s":"10.12345/associated"}]}})
        self.assertEqual(execute("hal", "resolve", "hal-00012345v1", get), [])
        card = execute("hal", "resolve", "hal-00012345v2", get)[0]
        self.assertEqual((card["kind"], card["id"], card["url"]), ("thesis", "hal-00012345v2", "https://hal.science/hal-00012345v2"))
        self.assertNotIn("doi", card)
        self.assertIn(dict(type="associated_doi", id="10.12345/associated"), card["relations"])

    def test_explicit_zenodo_manifest_preserves_scope_of_reported_release_and_license(self):
        row = dict(id=43, conceptdoi="10.12345/catalogue", doi="10.12345/external",
                   metadata=dict(title="Illustrated books", resource_type={"type":"dataset"}, version="2",
                                 license={"id":"cc-by-4.0"}, access_right="restricted",
                                 related_identifiers=[dict(identifier="10.12345/cited", scheme="doi", relation="cites")]),
                   files=[dict(id="a-b", key="books.csv", size=37, checksum="md5:abc",
                               links={"self":"https://example.test/hidden-download"})])
        get = response(row)
        hit = execute("zenodo", "resolve", "43", get)[0]
        self.assertNotIn("doi", hit)
        self.assertIn(dict(type="associated_doi", id="10.12345/external"), hit["relations"])
        common = execute("zenodo", "resolve", "43", response({**row, "doi":row["conceptdoi"]}))[0]
        self.assertNotIn("doi", common)
        self.assertIn(dict(type="is_version_of", id="10.12345/catalogue"), common["relations"])
        self.assertNotIn("version_doi", hit)
        self.assertIn(dict(type="cites", id="10.12345/cited"), hit["relations"])
        file = execute("zenodo", "file_manifest", "43", get)[0]
        self.assertEqual((file["title"], file["file_access"], file["size_bytes"]), ("books.csv", "restricted", 37))
        self.assertNotIn("license_url",file)
        self.assertNotIn("hidden-download",repr(file))
        self.assertEqual(get.call_count, 2)

    def test_dataverse_manifest_requires_exact_dataset_and_published_version(self):
        row = dict(datasetPersistentId="doi:10.12345/catalogue", versionState="RELEASED", versionNumber=2, versionMinorNumber=1,
                   files=[dict(label="books.csv", restricted=True, dataFile=dict(id=18, filesize=37, checksum=dict(type="MD5",value="abc")))])
        get = response(dict(data=row))
        self.assertEqual(execute("harvard_dataverse", "file_manifest", "10.12345/catalogue#2.0", get), [])
        self.assertEqual(execute("harvard_dataverse", "file_manifest", "10.12345/other#2.1", get), [])
        hit = execute("harvard_dataverse", "file_manifest", "10.12345/catalogue#2.1", get)[0]
        self.assertEqual((hit["restricted"], hit["checksum"], hit["version"]), (True, "md5:abc", "2.1"))
        self.assertIn("version=2.1", hit["url"])
        self.assertIn("/versions/2.1?", get.call_args.args[0])
        self.assertEqual(execute("harvard_dataverse", "file_manifest", "10.12345/catalogue#2.1",
                                 response(dict(data={**row, "versionState":"DRAFT"}))), [])

    def test_openalex_paid_or_unknown_budget_stops_before_search(self):
        normal = dict(daily_budget_usd=1, daily_remaining_usd=0.2, prepaid_balance_usd=0,
                      endpoint_costs_usd=dict(search=0.001))
        for override in ({"daily_budget_usd":20}, {"prepaid_balance_usd":1}, {"daily_remaining_usd":0.0001},
                         {"daily_remaining_usd":"NaN"}, {"endpoint_costs_usd":{}}, {"endpoint_costs_usd":{"search":0}}):
            get = response({"rate_limit":{**normal, **override}})
            with self.subTest(override=override), patch.dict("os.environ",{"SPRUT_OPENALEX_KEY":"secret",
                      "SPRUT_OPENALEX_FREE_ACCOUNT":"1"}), self.assertRaisesRegex(SourceError, "free_budget_unverified"):
                execute("openalex","search_free_key","books",get)
            self.assertEqual(get.call_count, 1)
            self.assertEqual(get.call_args.args[0], "https://api.openalex.org/rate-limit")
        with patch.dict("os.environ",{"SPRUT_OPENALEX_KEY":"secret","SPRUT_OPENALEX_FREE_ACCOUNT":""}):
            get = Mock()
            with self.assertRaisesRegex(SourceError,"free_account_confirmation_required"):
                execute("openalex","search_free_key","books",get)
            get.assert_not_called()

    def test_openalex_opt_in_is_local_and_preserves_only_selected_oa_and_reference_fields(self):
        budget = {"api_key":"SECRET_FIXTURE","rate_limit":{"daily_budget_usd":1,"daily_remaining_usd":0.2,
                  "prepaid_balance_usd":0,"endpoint_costs_usd":{"search":0.001}}}
        works = {"results":[{"id":"https://openalex.org/W1", "title":"Books", "referenced_works":["https://openalex.org/W9"],
                 "best_oa_location":dict(landing_page_url="https://example.test/books", version="acceptedVersion",
                                         license="cc-by", is_oa=True)}]}
        with patch.dict("os.environ", {"SPRUT_OPENALEX_KEY":"SECRET_FIXTURE","SPRUT_OPENALEX_FREE_ACCOUNT":"1"}):
            get = Mock(side_effect=[json.dumps(obj).encode() for obj in (budget,works)])
            public_result = execute("openalex", "search_free_key", "books", get)[0]
            self.assertTrue(all("SECRET_FIXTURE" not in c.args[0] for c in get.call_args_list))
            self.assertEqual(get.call_args.kwargs["headers"], {"Authorization":"Bearer SECRET_FIXTURE"})
            public = response(works)
            execute("openalex", "search", "books", public)
            self.assertFalse(public.call_args.kwargs.get("headers"))
        self.assertEqual(public_result["id"], "W1")
        hit = execute("openalex", "resolve", "W1", response(works["results"][0]))[0]
        self.assertEqual(hit["relations"], [dict(type="references",id="W9")])
        self.assertEqual(hit["oa_location"]["version"], "acceptedVersion")
        self.assertNotIn("SECRET_FIXTURE", repr(hit))

    def test_biorxiv_versions_link_to_a_distinct_published_doi(self):
        row = dict(doi="10.12345/preprint",server="biorxiv",version="2",title="Library volumes",published="10.12345/journal")
        hit = execute("biorxiv", "resolve", "10.12345/preprint", response({"collection":[row]}))[0]
        self.assertEqual((hit["doi"],hit["version"]), ("10.12345/preprint","2"))
        self.assertIn(dict(type="is_preprint_of",id="10.12345/journal"), hit["relations"])

    def test_bad_identifiers_rejected_before_network(self):
        get = Mock(side_effect=AssertionError("unexpected network call"))
        for source, op, v in [("github","latest_release","../../secrets"),("pmc","passage","PMC12"),
                              ("biorxiv","resolve","10.12345/x/../path"),("arxiv","resolve","https://example.org"),
                              ("re3data","resolve","Zenodo")]:
            with self.subTest(source=source), self.assertRaises(ValueError):
                execute(source,op,v,get)
        get.assert_not_called()
