"""Regression cases for metadata reconciliation and local provider cooldowns."""
import unittest
from email.message import Message
from urllib.error import HTTPError
from unittest.mock import patch

from sprut_search import source_http
from sprut_search.records import reconcile


def entry(provider, **fields):
    return {"title": "Fixture work", "provider": provider, **fields}


class Reconciliation(unittest.TestCase):
    def test_bridge_preserves_first_nonempty_author_list_and_per_source_rank(self):
        result = reconcile([
            (entry("crossref", doi="10.1234/work", authors=[]), 3),
            (entry("europe_pmc", pmid="101", authors=["A. Example"]), 2),
            (entry("europe_pmc", doi="10.1234/work", pmid="101", authors=["Other"]), 4),
        ])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["authors"], ["A. Example"])
        self.assertEqual(result[0]["source_ranks"], {"crossref": 3, "europe_pmc": 2})

    def test_disagreeing_dois_keep_ambiguous_shared_pmid_separate(self):
        rows = [
            (entry("first", doi="10.1234/a", pmid="101"), 1),
            (entry("second", doi="10.1234/b", pmid="101"), 1),
            (entry("third", pmid="101"), 1),
        ]
        result = reconcile(rows)
        self.assertEqual(len(result), 3)
        self.assertTrue(all(r.get("identity_conflict") for r in result))
        self.assertEqual(len({r["record_id"] for r in result}), 3)
        self.assertEqual(result, reconcile(rows))

    def test_request_skipped_during_cooldown_is_distinguishable(self):
        with patch.dict(source_http._cooldowns, {"eric": (float("inf"), "rate_limited")}), \
                patch.object(source_http, "build_opener") as opener:
            with self.assertRaises(source_http.SourceError) as error:
                source_http.fetch("eric", source_http.BASE["eric"])
        self.assertEqual(error.exception.code, "cooldown")
        opener.return_value.open.assert_not_called()

    def test_shorter_concurrent_retry_after_cannot_replace_longer_wait(self):
        url = source_http.BASE["eric"]
        headers = Message()
        headers["Retry-After"] = "3"
        def throttled(*args, **kwargs):
            # Another request has already received a longer Retry-After.
            source_http._cooldowns["eric"] = (500.0, "rate_limited")
            raise HTTPError(url, 429, "rate", headers, None)

        with patch.dict(source_http._cooldowns, {}, clear=True), \
                patch.object(source_http.time, "monotonic", return_value=100.0), \
                patch.object(source_http, "build_opener") as opener:
            opener.return_value.open.side_effect = throttled
            with self.assertRaises(source_http.SourceError):
                source_http.fetch("eric", url)
            self.assertEqual(source_http._cooldowns["eric"][0], 500.0)
