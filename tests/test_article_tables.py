"""Synthetic article tests for reading values with unchanged context and rights."""
import json
from unittest import TestCase
from unittest.mock import patch

from sprut_search import sources
from sprut_search.article_tables import headings, select_cell
from sprut_search.engine import Engine
from sprut_search.source_jats import parse_passages
from sprut_search.report import markdown
from test_sources import article

DOI = "10.1234/orchard"
TABLE = """<table-wrap id="t4"><label>Table 4</label><caption><title>Daily temperature changes.</title></caption>
<alternatives><graphic/><table><thead>
<tr><th rowspan="2">Season</th><th rowspan="2">Site</th><th colspan="2">Maximum</th></tr>
<tr><th>Δ°C (95% CI)</th><th>p</th></tr></thead>
<tbody><tr><td rowspan="2">Summer</td><td>North</td><td>-0.5 (0.1)</td><td>0.04</td></tr>
<tr><td>South</td><td>+0.3 (0.2)</td><td>0.05</td></tr></tbody></table></alternatives>
<table-wrap-foot><fn><p>Values refer to the upstream control.</p></fn></table-wrap-foot></table-wrap>"""


def passages(table=TABLE, grant=None):
    kw = {"grant": grant} if grant else {}
    return parse_passages(article(body=table, **kw), "PMC10", DOI)


def resolve_doi(provider, identifier):
    if provider != "europe_pmc":
        return []
    return [dict(provider=provider, doi=DOI, title="Orchard sensors", pmcid="PMC10", kind="publication",
                 integrity="unknown", url="https://doi.org/" + DOI, source_url="https://europepmc.org/articles/PMC10")]


class TableTests(TestCase):
    def test_unique_country_in_a_table_with_repeated_countries_and_city_labels(self):
        grid = """<table-wrap id="t1"><label>Table 1</label><caption><title>Site samples.</title></caption>
        <table><thead><tr><th>Country</th><th>City(ies)</th><th>No. Samples</th></tr></thead><tbody>
        <tr><td>Coast</td><td>East</td><td>7</td></tr><tr><td>Coast</td><td>West</td><td>–</td></tr>
        <tr><td>Highland</td><td>Hilltown</td><td>21</td></tr></tbody></table></table-wrap>"""
        rows = passages(grid)
        with patch.object(sources, "resolve", side_effect=resolve_doi), \
                patch.object(sources, "read_passages", return_value=rows):
            result = Engine().read_table(DOI, table="Table 1", row="highland", column="No. Samples")
        self.assertEqual(result["status"], "ok")
        cell = result["cell"]
        self.assertEqual((cell["row"], cell["column"], cell["value"]), ("Highland / Hilltown", "No. Samples", "21"))
        self.assertEqual(cell["row_headers"], ["Country", "City(ies)"])
        self.assertEqual(result["evidence"][0]["locator"], "table-wrap#t1/tbody/tr[3]/cell[3]")
        self.assertEqual(select_cell(rows, "Coast", "No. Samples"), [])
        self.assertEqual(select_cell(rows, "Coast / East", "No. Samples")[0]["table"]["value"], "7")
        self.assertFalse(headings(passages(grid.replace("City(ies)", "City population"))))
        self.assertFalse(headings(passages(grid.replace("<caption>", "<attrib>External work</attrib><caption>"))))

    def test_row_column_hierarchy_units_and_context(self):
        result = passages()
        table, = headings(result)
        self.assertEqual(table["rows"], ["Summer / North", "Summer / South"])
        self.assertEqual(table["columns"], ["Maximum / Δ°C (95% CI)", "Maximum / p"])
        cell, = select_cell(result, "SUMMER / South", "Maximum / Δ°C (95% CI)", "Table 4")
        self.assertEqual(cell["table"]["value"], "+0.3 (0.2)")
        self.assertEqual(cell["table"]["row_headers"], ["Season", "Site"])
        self.assertIn("upstream control", cell["table"]["note"])
        self.assertEqual(cell["locator"], "table-wrap#t4/tbody/tr[2]/cell[3]")
        self.assertEqual(cell["url"], "https://europepmc.org/articles/PMC10#t4")

    def test_restricted_credit_malformed_or_footnote_specific_tables(self):
        cases = [
            TABLE.replace("<caption>", "<attrib>Other authors</attrib><caption>"),
            TABLE.replace("Daily temperature changes.", "Adapted from a separate work."),
            TABLE.replace("upstream control", "values taken from an earlier review"),
            TABLE.replace('rowspan="2">Summer', 'rowspan="3">Summer'),
            TABLE.replace("0.04", '<xref rid="f1">0.04</xref>'),
            TABLE.replace("</fn>", "</fn><fn><p>Only the reference plot.</p></fn>"),
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertFalse(headings(passages(case)))
        with self.assertRaisesRegex(sources.SourceError, "rights_unknown"):
            passages(grant="https://creativecommons.org/licenses/by-nc/4.0/")
        merged = passages(TABLE.replace("+0.3 (0.2)", "<p>2</p><p>7</p>"))
        self.assertFalse(select_cell(merged, "Summer / South", "Maximum / Δ°C (95% CI)"))

    def test_read_labels_cell_and_cached_citation(self):
        with patch.object(sources, "resolve", side_effect=resolve_doi), patch.object(sources, "fetch", return_value=article(body=TABLE)):
            engine = Engine()
            index = engine.read_table(DOI)
            self.assertEqual(index["status"], "ok")
            self.assertIn("Maximum / p", markdown(index))
            report = engine.read_table(DOI, table="Table 4", row="Summer / North", column="Maximum / Δ°C (95% CI)")
            self.assertEqual(report["cell"]["value"], "-0.5 (0.1)")
            self.assertEqual(report["counts"]["passages_used"], 1)
            ev, = report["evidence"]
            self.assertEqual(engine.read_evidence(report["run_id"], ev["evidence_id"])["evidence"], ev)
            self.assertIn("upstream control", markdown(report))
            wrong = engine.read_table(DOI, row="Summer", column="Temperature")
            self.assertEqual((wrong["status"], wrong["reason"], wrong["evidence"]), ("partial", "cell_not_found", []))

    def test_claims_offline_privacy_and_editorial_status(self):
        with patch.object(sources, "resolve", side_effect=AssertionError("network blocked")):
            self.assertEqual(Engine().verify_claim("Private: a field result.", DOI)["status"], "needs_clarification")
            self.assertEqual(Engine().read_table(DOI, row="X")["status"], "invalid_input")
            self.assertEqual(Engine("offline").verify_claim("A public claim", DOI)["verdict"], "insufficient")
            self.assertEqual(Engine().verify_claim("A public claim", "PMC10")["status"], "invalid_input")
        def corrected(provider, identifier):
            return [dict(row, integrity="corrected") for row in resolve_doi(provider, identifier)]
        with patch.object(sources, "resolve", side_effect=corrected), patch.object(sources, "read_passages") as read:
            report = Engine().verify_claim("Each orchard plot used three independent thermometers.", DOI)
            self.assertEqual((report["verdict"], report["reason"]), ("insufficient", "check_record_and_editorial_notices"))
            read.assert_not_called()

    def test_exact_claim_and_citation(self):
        with patch.object(sources, "resolve", side_effect=resolve_doi), patch.object(sources, "fetch", return_value=article()):
            engine = Engine()
            report = engine.verify_claim("Each orchard plot used three independent thermometers.", DOI)
            self.assertEqual((report["status"], report["verdict"]), ("ok", "supports"))
            self.assertIn("sec#s1/p", markdown(report))
            self.assertEqual(report["evidence"][0]["license"], "CC BY 4.0")

    def test_registry_outage_preserves_source_result_and_flags_incomplete_coverage(self):
        def fetch_metadata(provider, identifier):
            if provider == "crossref":
                raise sources.SourceError("crossref", "rate_limited")
            return resolve_doi(provider, identifier)
        with patch.object(sources, "resolve", side_effect=fetch_metadata), patch.object(sources, "fetch", return_value=article()):
            r = Engine().verify_claim("Each orchard plot used three independent thermometers.", DOI)
            self.assertEqual((r["status"], r["verdict"]), ("partial", "supports"))
            self.assertIn("editorial", " ".join(r["gaps"]))

    def test_id_converter_only_matches_one_exact_live_record(self):
        payload = {"records":[{"doi": DOI, "pmcid": "PMC10"}]}
        with patch.object(sources, "fetch", return_value=json.dumps(payload)):
            self.assertEqual(sources.pmc_id(DOI), ["PMC10"])
        payload["records"].append({"doi": DOI, "pmcid":"PMC11"})
        with patch.object(sources, "fetch", return_value=json.dumps(payload)), self.assertRaisesRegex(sources.SourceError, "identity_mismatch"):
            sources.pmc_id(DOI)
        with patch.object(sources, "fetch", return_value=b'{"records":[{"doi":"10.1234/orchard","pmcid":"PMC10","live":false}]}'):
            self.assertEqual(sources.pmc_id(DOI), [])
