"""Exercise the one-shot terminal agent contract through the real MCP SDK."""

import json
import shlex
import unittest
from importlib.util import find_spec


@unittest.skipUnless(find_spec("mcp"), "Install .[mcp] to test MCP")
class OneShotTests(unittest.IsolatedAsyncioTestCase):
    async def test_guides_agree_with_live_schemas_and_recover_an_invalid_call(self):
        from jsonschema import validate
        from mcp.shared.memory import create_connected_server_and_client_session
        from sprut_search.engine import Engine
        from sprut_search.mcp import create_server
        from sprut_search.mcp_client import dispatch

        program = "/test path/call"
        async with create_connected_server_and_client_session(create_server(Engine(profile="offline"))) as session:
            async def call(*args):
                return await dispatch(session, "server instructions", list(args), program)

            code, index = await call()
            self.assertEqual((code, index["instructions"]), (0, "server instructions"))
            self.assertEqual(index["tools"]["catalog"]["required"], ["source", "method"])
            self.assertEqual(shlex.split(index["help"]), [program, "help", "catalog"])
            server_tools = {t.name: t for t in (await session.list_tools()).tools}
            for name in index["tools"]:
                with self.subTest(name=name):
                    code, info = await call("help", name)
                    self.assertEqual((code, info["input_schema"]), (0, server_tools[name].inputSchema))
                    executable, example_name, example = shlex.split(info["example_command"])
                    self.assertEqual((executable, example_name), (program, name))
                    validate(json.loads(example), server_tools[name].inputSchema)
                    self.assertEqual(info["example_argv"], [program, name, example])

            windows_program = r"C:\Research Tools\Scripts\sprut-search-call.exe"
            _, windows_help = await dispatch(session, "", ["help", "catalog"], windows_program)
            self.assertEqual(windows_help["command_shell"], "POSIX")
            self.assertEqual(windows_help["example_argv"][:2], [windows_program, "catalog"])
            self.assertEqual(json.loads(windows_help["example_argv"][2])["method"], "resolve")

            for invalid in ('{"source":"usgs","operation":"resolve"}', "{", "[]"):
                code, error = await call("catalog", invalid)
                self.assertEqual(code, 1)
                self.assertIn("method", json.loads(shlex.split(error["example_command"])[2]))
                self.assertEqual(shlex.split(error["help"]), [program, "help", "catalog"])
            for invalid in ('{"intent":"private-test-marker"}', '{"private-test-marker":1}'):
                code, error = await call("sources_status", invalid)
                self.assertEqual(code, 1)
                self.assertNotIn("private-test-marker", json.dumps(error))
            code, response = await call("sources_status", '{"source":"usgs"}')
            self.assertEqual((code, response["status"]), (0, "ok"))
            code, response = await call("catalog", '{"source":"usgs","method":"no_such_method"}')
            self.assertEqual((code, response["status"]), (0, "invalid_input"))
            self.assertEqual(shlex.split(response["source_help"])[1:], ["sources_status", '{"source": "usgs"}'])
            code, response = await call("check_quantity", '{"reported":"14 μcd/m²","draft":"14 мкд/м²"}')
            self.assertEqual((code, response["comparison"], response["http_requests"]), (0, "different_value", 0))

    async def test_local_display_only_permission_is_preserved_through_helper(self):
        from mcp.shared.memory import create_connected_server_and_client_session
        from sprut_search.engine import Engine
        from sprut_search.mcp import create_server
        from sprut_search.mcp_client import dispatch

        async with create_connected_server_and_client_session(create_server(Engine())) as session:
            code, response = await dispatch(session, "", ["catalog", '{"source":"kegg","method":"release","value":"current"}'],
                                            "sprut-search-call")
        self.assertEqual((code, response["status"], response["http_requests"]), (0, "not_called", 0))
        self.assertEqual(response["coverage"][0]["reason"], "local_display_only")
