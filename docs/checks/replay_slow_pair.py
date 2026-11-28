"""Replay a recorded primary paper and a delayed second DOI through installed SPRUT over stdio.

Pass a directory containing the Europe PMC lite response (metadata.json) and the original
full-text XML (article.xml) for PMC4822884. The trial report links both upstream inputs.
The local server never contacts an index. Only the HTTP destination is replaced.
"""

import argparse
import asyncio
import json
import io
import time
import sys
import threading
from contextlib import contextmanager, nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import quote, unquote, urlsplit
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

FAST = "10.1371/journal.pone.0151962"
SLOW = "10.1371/journal.pone.0316704"
PMCID = "PMC4822884"


@contextmanager
def local_index(directory, read_only):
    data = (directory / 'metadata.json').read_bytes()
    article = (directory / 'article.xml').read_bytes()
    record, = json.loads(data)["resultList"]["result"]
    if (record["doi"], record["pmcid"]) != (FAST, PMCID):
        raise ValueError("The recorded metadata does not match the reference paper.")
    stop = threading.Event()

    def document(url):
        if url.hostname == "www.ebi.ac.uk":
            if url.path.endswith("/" + PMCID + "/fullTextXML"):
                return article
            if url.path.endswith("/search") and FAST in unquote(url.query):
                return data
        return None

    from sprut_search import source_http
    if read_only:
        class RecordedTransport:
            def open(self, request, timeout):
                url = urlsplit(request.full_url)
                if SLOW in unquote(url.path + url.query):
                    time.sleep(timeout)
                    raise TimeoutError()
                body = document(url)
                if body is None:
                    raise HTTPError(request.full_url, 404, "Not in recording", {}, None)
                return io.BytesIO(body)

        # No external traffic to charge to the owner's disk-backed hourly quota.
        # SPRUT's shared per-run attempt limit and deadlines remain active.
        with patch.object(source_http, "build_opener", return_value=RecordedTransport()), \
                patch.object(source_http.quota, "reserve", return_value=None):
            yield
        return

    class Index(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(unquote(self.path[1:]))
            if SLOW in unquote(url.path + url.query):
                stop.wait(90)
                return
            result = document(url)
            self.send_response(200 if result else 404)
            self.send_header("Content-Length", str(len(result or b"")))
            self.end_headers()
            if result:
                self.wfile.write(result)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Index) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.05,))
        thread.start()
        local = build_opener(ProxyHandler({}))

        class Transport:
            def open(self, request, timeout):
                dest = f"http://127.0.0.1:{server.server_port}/" + quote(request.full_url, safe="")
                return local.open(dest, timeout=timeout)

        try:
            with patch.object(source_http, "build_opener", return_value=Transport()):
                yield
        finally:
            stop.set()
            server.shutdown()
            thread.join()


async def research(directory, reverse, seconds, read_only):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from sprut_search.mcp_client import dispatch

    papers = [SLOW, FAST] if reverse else [FAST, SLOW]
    question = f"What were the results for cats kept solely inside in {papers[0]} versus {papers[1]}?"
    with (nullcontext() if read_only else TemporaryDirectory()) as cache:
        params = StdioServerParameters(command=sys.executable, args=["-B", "-I", str(Path(__file__).resolve()),
                                      str(directory.resolve()), "--server", *(["--read-only"] if read_only else [])],
                                      env={"XDG_CACHE_HOME": cache} if cache else {})
        async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
            init = await session.initialize()
            return await dispatch(session, init.instructions, ["--brief", "research", json.dumps(
                {"question": question, "budget_seconds": seconds})], "sprut-search-call")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--server", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--slow-first", action="store_true")
    parser.add_argument("--read-only", action="store_true",
                        help="Use recorded responses in memory, without a loopback socket or temporary cache.")
    parser.add_argument("--seconds", type=int, choices=range(1, 66), default=4, metavar="1–65")
    args = parser.parse_args()
    if args.server:
        from sprut_search.cli import main as cli
        with local_index(args.directory, args.read_only):
            return cli(["mcp", "--stdio"])
    code, result = asyncio.run(research(args.directory, args.slow_first, args.seconds, args.read_only))
    print(json.dumps(result, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
