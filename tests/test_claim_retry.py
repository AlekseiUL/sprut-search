"""A failed check is a reading lead. Repeating it must not imply a new measurement."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from io import BytesIO
import json
import unittest
from unittest.mock import patch

from sprut_search.engine import Engine
from sprut_search import sources


DOI = "10.9999/ceramics"
OTHER = "10.9999/other-ceramics"
CLAIM = "The ceramic coating increased reflectance by 8%."
LEAD = "The ceramic coating had higher reflectance after heating."


def passage(text, locator="sec#results/p[1]"):
    return dict(doi=DOI, text=text, locator=locator, section="Results", url="https://example.org/ceramics#results",
                license="CC BY 4.0", license_url="https://creativecommons.org/licenses/by/4.0/",
                attribution="Research Group")


class ClaimRetries(unittest.TestCase):
    def setUp(self):
        self.engine = Engine()
        self.record = dict(title="Ceramic coatings", provider="crossref", pmcid="PMC900012", kind="publication",
                           url="https://example.org/ceramics", source_url="https://example.org/index")
        def lookup(provider, doi):
            return [dict(self.record, doi=doi)] if provider == "crossref" else []
        self.patched("socket.getaddrinfo", side_effect=AssertionError("unexpected DNS lookup"))
        self.resolve = self.patched("sprut_search.sources.resolve", side_effect=lookup)
        self.read = self.patched("sprut_search.sources.read_passages", return_value=[passage(LEAD)])
        self.pmc = self.patched("sprut_search.sources.pmc_id", return_value=[])

    def patched(self, target, **options):
        patched = patch(target, **options)
        self.addCleanup(patched.stop)
        return patched.start()

    def test_replay_preserves_review_and_original_coverage_without_http(self):
        # Exercise the actual HTTP-attempt counter using an in-memory response.
        opener = self.patched("sprut_search.source_http.build_opener").return_value
        opener.open.side_effect = lambda *args, **kw: BytesIO(b"fixture")
        self.patched("sprut_search.source_http.quota.reserve")
        def read(*args, **kw):
            sources.fetch("test", "https://example.org/ceramics", prefixes=["https://example.org/ceramics"])
            return [passage(LEAD)]
        self.read.side_effect = read
        first = self.engine.verify_claim(CLAIM, DOI)
        self.assertEqual(first["verdict"], "insufficient")
        self.assertTrue(first["review_passages"])
        self.assertEqual(first["http_requests"], 1)
        saved = deepcopy(first)
        first["review_passages"].clear()
        repeated = self.engine.verify_claim(CLAIM.replace("ceramic ", "ceramic  "), "https://doi.org/" + DOI.upper())
        self.assertEqual(repeated["http_requests"], 0)
        self.assertEqual(repeated["retry"]["previous_http_requests"], 1)
        self.assertEqual(repeated["retry"]["scope"], "claim")
        for field in ("reason", "run_id", "checked_at", "coverage", "gaps", "review_passages", "evidence"):
            self.assertEqual(repeated[field], saved[field])
        self.assertEqual((opener.open.call_count, self.read.call_count, self.resolve.call_count), (1, 1, 3))
        repeated["coverage"].clear()
        self.assertEqual(self.engine.verify_claim(CLAIM, DOI)["coverage"], saved["coverage"])
        json.dumps(repeated)

    def test_conflicting_evidence_keeps_the_original_handles(self):
        self.read.return_value = [passage(CLAIM), passage(CLAIM.replace("increased", "decreased"), "p#other")]
        original = self.engine.verify_claim(CLAIM, DOI)
        self.assertEqual(original["reason"], "conflicting_passages")
        self.assertEqual(len(original["evidence"]), 2)
        repeated = self.engine.verify_claim(CLAIM, DOI)
        self.assertEqual(repeated["evidence"], original["evidence"])
        for item in repeated["evidence"]:
            stored = self.engine.read_evidence(repeated["run_id"], item["evidence_id"])
            self.assertEqual(stored["evidence"], item)
        self.read.assert_called_once()

    def test_locator_seen_in_article_but_never_returned_in_leads_and_new_success(self):
        real = "p#results_13"
        self.read.return_value = [passage(CLAIM, real)]
        failed = self.engine.verify_claim(CLAIM, DOI, locator="wrong")
        self.assertEqual(failed["reason"], "locator_unavailable")
        self.assertFalse(failed.get("review_passages"))
        for locator in (None, "also wrong"):
            skipped = self.engine.verify_claim(CLAIM, DOI, locator=locator)
            self.assertEqual((skipped["retry"]["scope"], skipped["reason"]), ("location", "new_location_needed"))
            self.assertEqual(skipped["retry"]["checked_locator"], "wrong")
            self.assertEqual(skipped["retry"]["previous_reason"], failed["reason"])
            self.assertFalse(skipped["evidence"])
        self.assertEqual(self.read.call_count, 1)
        self.assertEqual(self.engine.verify_claim(CLAIM, DOI, locator=real)["verdict"], "supports")
        self.assertEqual(self.engine.verify_claim(CLAIM, DOI)["verdict"], "supports")
        self.assertEqual(self.read.call_count, 3)

    def test_access_gap_across_different_assertions_is_only_source_metadata(self):
        self.record.pop("pmcid")
        original = self.engine.verify_claim(CLAIM, DOI)
        self.assertEqual(original["reason"], "archive_copy_unavailable")
        for suffix in ("thickness", "density", "duration", "variation"):
            question = "The fixture measured " + suffix + "."
            gap = self.engine.verify_claim(question, DOI)
            self.assertEqual((gap["reason"], gap["retry"]["scope"]), ("archive_copy_unavailable", "source_access"))
            self.assertEqual((gap["question"], gap["http_requests"]), (question, 0))
            self.assertEqual(gap["retry"]["previous_run_id"], original["run_id"])
            self.assertNotEqual(gap["run_id"], original["run_id"])
            self.assertNotIn(CLAIM, json.dumps(gap))
            self.assertFalse(gap["evidence"] or gap["claims"] or gap.get("review_passages"))
        self.assertEqual(self.resolve.call_count, 3)
        self.pmc.assert_called_once()
        self.engine.verify_claim(CLAIM, OTHER)
        Engine().verify_claim(CLAIM, DOI)
        self.assertEqual(self.pmc.call_count, 3)

    def test_transient_failure_keeps_other_claims_eligible(self):
        self.record.pop("pmcid")
        self.pmc.side_effect = sources.SourceError("pmc", "timeout")
        original = self.engine.verify_claim(CLAIM, DOI)
        self.assertEqual(original["reason"], "archive_copy_unavailable")
        self.assertEqual(self.engine.verify_claim(CLAIM, DOI)["retry"]["scope"], "claim")
        self.assertEqual(self.engine.verify_claim(CLAIM, DOI, locator="guessed")["retry"]["scope"], "location")
        self.assertEqual(self.pmc.call_count, 1)
        self.engine.verify_claim("The heated ceramic had a lower density.", DOI)
        self.assertEqual(self.pmc.call_count, 2)

    def test_source_notice_supersedes_old_leads_and_fresh_access_clears_notice(self):
        original = self.engine.verify_claim(CLAIM, DOI)
        self.assertTrue(original["review_passages"])
        self.read.side_effect = sources.SourceError("europe_pmc", "editorial_notice")
        changed = self.engine.verify_claim("The measured difference was 5%.", DOI)
        self.assertEqual(changed["reason"], "editorial_notice")
        repeated = self.engine.verify_claim(CLAIM, DOI)
        self.assertEqual((repeated["retry"]["scope"], repeated["reason"]), ("source_access", "editorial_notice"))
        self.assertFalse(repeated.get("review_passages"))
        self.read.side_effect = None
        self.read.return_value = [passage(CLAIM)]
        self.engine.read_table(DOI)
        self.assertEqual(self.engine.verify_claim(CLAIM, DOI)["verdict"], "supports")

    def test_different_units_and_updated_text_at_the_same_location(self):
        first = self.engine.verify_claim(CLAIM, DOI)
        self.assertEqual(first["verdict"], "insufficient")
        second = self.engine.verify_claim(CLAIM.replace("8%", "8 mV"), DOI)
        self.assertNotIn("retry", second)
        self.read.return_value = [passage(CLAIM)]
        self.engine.read_table(DOI)
        self.assertEqual(self.engine.verify_claim(CLAIM, DOI)["verdict"], "supports")

    def test_input_boundaries_are_checked_before_replay(self):
        self.engine.verify_claim(CLAIM, DOI)
        self.assertEqual(self.engine.verify_claim(CLAIM, DOI, profile="offline")["reason"], "offline_metadata_only")
        self.assertEqual(self.engine.verify_claim(CLAIM, DOI, locator=["paragraph"])["status"], "invalid_input")
        self.assertEqual(self.engine.verify_claim(CLAIM, DOI, locator="x@example.org")["status"], "needs_clarification")
        self.assertEqual(self.engine.verify_claim(CLAIM, DOI, locator="offline only")["profile"], "offline")
        self.assertEqual(self.read.call_count, 1)
        self.assertEqual(self.resolve.call_count, 3)

    def test_concurrent_calls_and_bounded_history(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            reports = list(pool.map(lambda _: self.engine.verify_claim(CLAIM, DOI), range(5)))
        self.assertEqual(self.read.call_count, 1)
        self.assertEqual(sum("retry" in report for report in reports), 4)
        for i in range(32):
            self.engine.verify_claim(f"The reflectance change was {i} points.", DOI)
        self.assertNotIn("retry", self.engine.verify_claim(CLAIM, DOI))
        self.assertEqual(self.read.call_count, 34)


if __name__ == "__main__":
    unittest.main()
