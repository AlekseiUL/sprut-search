"""CLI contract and optional MCP transport. All tests run without provider access."""

import asyncio
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import find_spec
from io import StringIO
import json
import os
from pathlib import Path
import sys
from threading import Event
import unittest
from unittest.mock import Mock, patch

from sprut_search import cli
from sprut_search.cancel import checkpoint


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *args):
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = cli.main(args)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_limited_source_cannot_be_piped_stored_or_exported(self):
        with patch.dict(os.environ, {"SPRUT_KEGG_ACADEMIC": "1"}), patch("sprut_search.source_http.fetch") as network:
            for args in [
                ("catalog", "kegg", "release", "current"),
                ("research", "What is the current KEGG release?"),
                ("search", "What is the current KEGG release?", "--library", "unused.sqlite"),
            ]:
                with self.subTest(args=args):
                    code, out, _ = self.run_cli(*args, "--format", "json")
                    report = json.loads(out)
                    self.assertEqual((code, report["records"], report["http_requests"]), (3, [], 0))
                    self.assertEqual(report["coverage"][0]["reason"], "local_display_only")
            code, out, _ = self.run_cli("research", "What is the current KEGG release?", "--out", "unused")
            self.assertEqual((code, out), (64, ""))
            network.assert_not_called()

    def test_limited_source_can_be_viewed_in_an_eligible_terminal(self):
        output = StringIO()
        with patch.dict(os.environ, {"SPRUT_KEGG_ACADEMIC": "1"}), patch("sys.stdin.isatty", return_value=True), \
                patch.object(output, "isatty", return_value=True), redirect_stdout(output), \
                patch("sprut_search.source_http.fetch", return_value=b"kegg             Release 99.2+/05-09, May 23") as network:
            self.assertEqual(cli.main(["catalog", "kegg", "release", "current", "--format", "json"]), 0)
            self.assertEqual(json.loads(output.getvalue())["records"][0]["version"], "99.2+/05-09")
            network.assert_called_once()

    def test_all_source_errors_have_machine_readable_output(self):
        with patch.object(cli, "Engine") as factory:
            factory.return_value.research.return_value = {"status": "source_error"}
            code, out, _ = self.run_cli("research", "FAIR data identifiers", "--format", "json")
        self.assertEqual((code, json.loads(out)["status"]), (2, "source_error"))

    def test_no_escalation_from_configured_offline(self):
        with patch.dict(os.environ, SPRUT_SEARCH_PROFILE="offline"), patch.object(cli, "Engine") as factory:
            code, _, err = self.run_cli("research", "FAIR data identifiers", "--profile", "free-only")
        self.assertEqual(code, 64)
        self.assertIn("offline", err)
        factory.assert_not_called()

    def test_typo_in_owner_profile_fails_closed(self):
        with patch.dict(os.environ, SPRUT_SEARCH_PROFILE="ofline"), patch.object(cli, "Engine") as factory:
            code, _, _ = self.run_cli("sources")
        self.assertEqual(code, 64)
        factory.assert_not_called()

    def test_invalid_option_is_usage_error(self):
        code, out, _ = self.run_cli("research", "FAIR data identifiers", "--format", "bad")
        self.assertEqual((code, out), (64, ""))

    def test_cli_and_mcp_have_distinct_permissions(self):
        code, out, _ = self.run_cli("mcp", "--out", "./report")
        self.assertEqual((code, out), (64, ""))

    def test_compare_draft_quantity_without_network_or_mcp(self):
        with patch.object(cli, "Engine") as engine:
            code, out, _ = self.run_cli("check-quantity", "14 μcd/m²", "14 мкд/м²")
            result = json.loads(out)
            self.assertEqual((code, result["comparison"], result["http_requests"]), (0, "different_value", 0))
            engine.assert_not_called()


@unittest.skipUnless(find_spec("mcp"), "Install .[mcp] to test MCP")
class MCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_sdk_lists_tools_enforces_input_and_preserves_structured_content(self):
        from mcp.shared.memory import create_connected_server_and_client_session
        from sprut_search.mcp import create_server

        engine = Mock()
        engine.research.return_value = {"status": "needs_clarification", "clarification": "Что сравнить?"}
        async with create_connected_server_and_client_session(create_server(engine)) as client:
            listing = await client.list_tools()
            self.assertEqual({tool.name for tool in listing.tools},
                             {"research", "search", "resolve", "read_evidence", "sources_status", "catalog",
                              "verify_claim", "read_table", "check_quantity"})
            for tool in listing.tools:
                self.assertTrue(tool.annotations.readOnlyHint)
                self.assertFalse(tool.inputSchema["additionalProperties"])
            invalid = await client.call_tool("research", {"question": "тема", "out": "/tmp/x"})
            self.assertTrue(invalid.isError)
            engine.research.assert_not_called()
            reply = await client.call_tool("research", {"question": "тема"})
            self.assertFalse(reply.isError)
            self.assertEqual(reply.structuredContent, engine.research.return_value)
            self.assertEqual(json.loads(reply.content[0].text), reply.structuredContent)
            engine.research.assert_called_once_with(question="тема")

    async def test_stdio_process_offline_receives_same_catalog_as_cli(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        source = Path(cli.__file__).resolve().parents[1]
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "sprut_search", "mcp", "--stdio"],
            env={"PYTHONPATH": str(source), "SPRUT_SEARCH_PROFILE": "offline"},
        )
        output = StringIO()
        with redirect_stdout(output):
            cli.main(["sources", "--profile", "offline", "--format", "json"])
        async with stdio_client(params) as (incoming, outgoing):
            async with ClientSession(incoming, outgoing) as session:
                await session.initialize()
                catalog = await session.call_tool("sources_status", {})
                self.assertEqual(catalog.structuredContent, json.loads(output.getvalue()))
                refused = await session.call_tool("resolve", {
                    "identifier": "PMC4792175", "profile": "free-only"})
                self.assertEqual(refused.structuredContent["status"], "not_called")
                self.assertEqual(refused.structuredContent["coverage"], [])
                missing = await session.call_tool("read_evidence", {
                    "run_id": "previous-session", "evidence_id": "unknown"})
                self.assertEqual(missing.structuredContent["status"], "not_found")

    async def test_claim_and_read_evidence_through_stdio(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        source = Path(cli.__file__).resolve().parents[1]
        fixture = Path(__file__).with_name("stdio_fixture.py").resolve()
        params = StdioServerParameters(command=sys.executable, args=[str(fixture), "mcp", "--stdio"],
                                       env={"PYTHONPATH": str(source)})
        async with stdio_client(params) as (incoming, outgoing):
            async with ClientSession(incoming, outgoing) as session:
                await session.initialize()
                checked = await session.call_tool("verify_claim", {
                    "doi": "10.1234/orchard", "claim": "Each orchard plot used three independent thermometers."})
                self.assertFalse(checked.isError)
                report = checked.structuredContent
                self.assertEqual(report["verdict"], "supports")
                ev, = report["evidence"]
                original = await session.call_tool("read_evidence", {
                    "run_id": report["run_id"], "evidence_id": ev["evidence_id"]})
                self.assertEqual(original.structuredContent["evidence"], ev)
                # A continuing agent conversation gets the original unresolved check back
                # without spending more of its answer budget on the same lookup.
                arguments = {"claim": "The orchard observations applied everywhere all year.", "doi": "10.1234/orchard"}
                initial = (await session.call_tool("verify_claim", arguments)).structuredContent
                repeated = await session.call_tool("verify_claim", arguments)
                self.assertFalse(repeated.isError)
                self.assertEqual(initial["verdict"], "insufficient")
                self.assertEqual(repeated.structuredContent["verdict"], "insufficient")
                self.assertEqual(repeated.structuredContent["reason"], initial["reason"])
                self.assertEqual(repeated.structuredContent["http_requests"], 0)
                self.assertTrue(repeated.structuredContent["retry"]["suppressed"])
                tables = await session.call_tool("read_table", {"doi": "10.1234/orchard"})
                self.assertEqual(tables.structuredContent["available_tables"], [])
                wrong = await session.call_tool("verify_claim", {"claim": "A sample claim", "out": "/tmp/file"})
                self.assertTrue(wrong.isError)

    async def test_cancelled_request_cannot_start_another_provider_call(self):
        from mcp import types
        from mcp.shared.memory import create_connected_server_and_client_session
        from sprut_search.mcp import create_server

        first, advance, stopped = Event(), Event(), Event()
        second = Mock()

        def lookup(identifier):
            first.set()
            if not advance.wait(4):
                raise TimeoutError()
            try:
                checkpoint()
                second()
            finally:
                stopped.set()
            return {"status": "ok"}

        engine = Mock()
        engine.resolve.side_effect = lookup
        async with create_connected_server_and_client_session(create_server(engine)) as client:
            # initialize used id 0. Listing populates the client's schema cache.
            await client.list_tools()
            request_id = client._request_id
            ongoing = asyncio.create_task(client.call_tool("resolve", {"identifier": "PMC42"}))
            self.assertTrue(await asyncio.to_thread(first.wait, 3))
            try:
                await client.send_notification(types.ClientNotification(types.CancelledNotification(
                    params=types.CancelledNotificationParams(requestId=request_id))))
                await asyncio.wait_for(client.send_ping(), 2)
                advance.set()
                self.assertTrue(await asyncio.to_thread(stopped.wait, 3))
                second.assert_not_called()
            finally:
                advance.set()
                ongoing.cancel()
                await asyncio.gather(ongoing, return_exceptions=True)
