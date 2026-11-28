"""Opt-in live benchmark. Run this script with each installed wheel, outside CI."""
import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from sprut_search import source_http
from sprut_search.engine import Engine


def measure(question):
    start = time.monotonic()
    attempts = 0
    real_builder = source_http.build_opener

    def instrument(*args, **kwargs):
        client = real_builder(*args, **kwargs)
        raw_open = client.open

        def counted(request, timeout):
            nonlocal attempts
            remaining = 40 - (time.monotonic() - start)
            if attempts >= 4 or remaining <= 0:
                raise source_http.SourceError("benchmark", "budget_exhausted")
            attempts += 1
            return raw_open(request, timeout=min(timeout, remaining))

        client.open = counted
        return client

    with patch.object(source_http, "build_opener", side_effect=instrument):
        report = Engine().research(question, limit=5)
    rows = [dict(id=r.get("id") or r.get("record_id"), doi=r.get("doi"), title=r.get("title"), url=r.get("url"))
            for r in report.get("records", [])]
    return dict(status=report["status"], seconds=round(time.monotonic()-start, 2), http_requests=attempts,
                records=rows, locators=[e["locator"] for e in report.get("evidence", [])],
                gaps=report.get("gaps", []), conflicts=sum(bool(r.get("identity_conflict")) for r in report.get("records", [])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    cases = json.loads(Path(__file__).with_name("questions.json").read_text())
    with options.output.open("x", encoding="utf-8") as out:
        for key, _, _, question, _, _ in cases:
            result = measure(question)
            result.update(case=key, checked_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
            print(json.dumps(result, ensure_ascii=False), file=out, flush=True)
            time.sleep(1)
