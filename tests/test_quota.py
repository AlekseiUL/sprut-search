import multiprocessing
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from sprut_search import quota


HOST = "api.openaire.eu"


def arxiv_request_window(path):
    with patch.object(quota, "_database_path", return_value=Path(path)), patch.object(quota, "_ARXIV_INTERVAL", 0.05):
        with quota.connection_slot("export.arxiv.org", time.monotonic() + 5):
            start = time.monotonic()
            time.sleep(0.07)
            return start, time.monotonic()


def reserve_batch(path, attempts):
    admitted = 0
    with patch.object(quota, "_database_path", return_value=Path(path)):
        for _ in range(attempts):
            try:
                quota.reserve(HOST)
                admitted += 1
            except quota.LimitReached as exc:
                if exc.args != ("local_hourly_limit",):
                    raise
    return admitted


class QuotaTests(unittest.TestCase):
    def test_arxiv_serializes_independent_clients_and_preserves_the_gap(self):
        with tempfile.TemporaryDirectory() as root:
            path = str(Path(root) / "quota.sqlite3")
            with ProcessPoolExecutor(max_workers=2, mp_context=multiprocessing.get_context("spawn")) as pool:
                windows = sorted(pool.map(arxiv_request_window, [path] * 4))
            for (_, previous_end), (next_start, _) in zip(windows, windows[1:]):
                self.assertGreaterEqual(next_start - previous_end, 0.04)

    def test_busy_arxiv_slot_respects_deadline_without_blocking_other_providers(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "quota.sqlite3"
            with patch.object(quota, "_database_path", return_value=path), patch.object(quota, "_ARXIV_INTERVAL", 0.01):
                with quota.connection_slot("export.arxiv.org", time.monotonic() + 1):
                    with self.assertRaises(quota.SlotTimeout), quota.connection_slot("export.arxiv.org", time.monotonic() + 0.06):
                        self.fail("second connection entered while the first was open")
                    with quota.connection_slot("api.crossref.org", time.monotonic() + 0.01):
                        pass

    def test_processes_share_exactly_sixty_slots(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "cache" / "quota.sqlite3"
            with ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context("spawn")) as pool:
                counts = list(pool.map(reserve_batch, [str(path)] * 4, [24] * 4))
            self.assertEqual(sum(counts), 60)
            self.assertEqual(reserve_batch(path, 1), 0)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual([r[1] for r in db.execute("PRAGMA table_info(attempts)")], ["at_ns"])
                self.assertEqual(db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 60)

    def test_only_expired_reservations_are_replaced(self):
        with tempfile.TemporaryDirectory() as root, patch.object(quota, "_database_path", return_value=Path(root) / "quota.sqlite3"):
            with patch.object(quota.time, "time_ns", return_value=100):
                quota.reserve("API.OpenAIRE.EU.")
            with patch.object(quota.time, "time_ns", return_value=200):
                for _ in range(59):
                    quota.reserve(HOST)
            with patch.object(quota.time, "time_ns", return_value=100 + quota._HOUR_NS - 1):
                with self.assertRaisesRegex(quota.LimitReached, "^local_hourly_limit$"):
                    quota.reserve(HOST)
            with patch.object(quota.time, "time_ns", return_value=100 + quota._HOUR_NS):
                quota.reserve(HOST)
                with self.assertRaisesRegex(quota.LimitReached, "^local_hourly_limit$"):
                    quota.reserve(HOST)

    def test_unavailable_and_corrupt_stores_fail_closed(self):
        with tempfile.TemporaryDirectory() as root:
            broken = Path(root) / "broken"
            broken.write_bytes(b"not a database")
            for path in (broken, broken / "subdirectory" / "quota.sqlite3"):
                with self.subTest(path=path), patch.object(quota, "_database_path", return_value=path):
                    with self.assertRaisesRegex(quota.LimitReached, "^quota_store_unavailable$"):
                        quota.reserve(HOST)

    def test_unrelated_hosts_do_not_access_the_quota_store(self):
        with patch.object(quota, "_database_path", side_effect=AssertionError("unexpected disk access")):
            for host in ("api.crossref.org", "api.openaire.eu.example.org", "", None):
                self.assertIsNone(quota.reserve(host))
