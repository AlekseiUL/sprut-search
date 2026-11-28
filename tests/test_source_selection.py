"""Task discovery exposes the same usable operation through CLI and MCP."""
import json
import subprocess
import sys
import unittest
from importlib.util import find_spec
from unittest.mock import patch

from sprut_search.engine import Engine
from sprut_search.search_tasks import TASKS


class SelectionTests(unittest.TestCase):
    def test_every_shortlist_only_lists_executable_or_explicitly_classified_operations(self):
        engine = Engine("offline")
        with patch("sprut_search.source_http.fetch") as network:
            index = engine.sources_status()
            self.assertEqual(set(index["intents"]), set(TASKS))
            detail = engine.sources_status(details=True)["sources"]
            for intent, task in TASKS.items():
                with self.subTest(intent=intent):
                    result = engine.sources_status(intent=intent)
                    self.assertEqual(result["status"], "ok")
                    self.assertTrue(result["workflow"])
                    expected = set(task.operations)
                    seen = set()
                    for key, source in result["sources"].items():
                        self.assertEqual(source["capabilities"], list(source["operations"]))
                        for name, op in source["operations"].items():
                            seen.add(key + "." + name)
                            full_op = detail[key]["operations"][name]
                            self.assertEqual(op, {field: full_op[field] for field in op})
                            self.assertEqual(engine.sources_status(intent=intent, details=True)
                                             ["sources"][key]["operations"][name], full_op)
                            self.assertTrue(op["example"] and op["query_guidance"]["how"])
                    self.assertEqual(expected, seen)
            network.assert_not_called()

    def test_arguments_and_aliases(self):
        engine = Engine()
        for args in [dict(source="absent"), dict(intent="absent"), dict(source="USGS", intent="earthquakes")]:
            with self.subTest(args=args):
                self.assertEqual(engine.sources_status(**args)["status"], "invalid_input")
        self.assertIn("usgs", engine.sources_status(source="ComCat")["sources"])

    @unittest.skipUnless(find_spec("mcp"), "Install .[mcp] to test MCP")
    def test_intent_enum_matches_cli_and_engine(self):
        from sprut_search.mcp import tool_list
        description = next(t for t in tool_list() if t.name == "sources_status")
        self.assertEqual(set(description.inputSchema["properties"]["intent"]["enum"]), set(TASKS))
        raw = subprocess.check_output([sys.executable, "-m", "sprut_search", "sources", "--intent", "patents", "--format", "json"])
        result = json.loads(raw)
        self.assertEqual(result, Engine().sources_status(intent="patents"))
        self.assertEqual(result["sources"]["espacenet"]["operations"]["search"]["status"], "manual_only")
