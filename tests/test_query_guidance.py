"""Keep source-selection advice in sync with the public catalog contracts."""

import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from sprut_search import catalog, catalog_literature, query_guidance
from sprut_search.catalog_life_data import SPECS


class QueryGuidanceTests(unittest.TestCase):
    def test_every_operation_has_reviewed_guidance(self):
        directory = catalog.entries()
        operations = {(source, method) for source, entry in directory.items() for method in entry["operations"]}
        # A new connector needs advice for its actual input. The fixed-selector family
        # already has a provider-specific note and exact selector in its own contract.
        covered = set(query_guidance._RULES)
        covered.update((source, spec["operation"]) for source, spec in SPECS.items())
        for source, entry in directory.items():
            for method, op in entry["operations"].items():
                with self.subTest(source=source, method=method):
                    rule = query_guidance.for_operation(source, method, op)
                    self.assertEqual(set(rule), {"when", "how"})
                    self.assertTrue(all(isinstance(v, str) and v.strip() for v in rule.values()))
                    self.assertTrue(op["example"])
                    if op["status"] == "manual_only":
                        self.assertIn(source, query_guidance._MANUAL)
                        covered.add((source, method))
                    if op["status"] == "blocked":
                        self.assertIn(source, query_guidance._BLOCKED)
                        covered.add((source, method))
        self.assertEqual(operations, covered)

    def test_restricted_operations_explain_access_at_the_point_of_use(self):
        for source, entry in catalog.entries().items():
            for method, op in entry["operations"].items():
                with self.subTest(source=source, method=method):
                    advice = query_guidance.for_operation(source, method, op)["how"]
                    if op.get("delivery") == "local_display_only":
                        self.assertIn("Agents must skip", advice)
                    elif op["status"] == "implemented_unverified":
                        self.assertIn("unverified", advice)
                    elif op["status"] == "manual_only":
                        self.assertIn("manually", advice)
                    elif op["status"] == "blocked":
                        self.assertIn("Skip", advice)

    def test_fixed_selectors_use_the_source_contract(self):
        directory = catalog.entries()
        for source, spec in SPECS.items():
            if source == "bioregistry":
                continue  # Selects among multiple registered prefixes.
            method = spec["operation"]
            op = directory[source]["operations"][method]
            rule = query_guidance.for_operation(source, method, op)
            with self.subTest(source=source):
                self.assertEqual(rule["when"], spec["note"])
                self.assertIn(repr(op["example"]), rule["how"])

    def test_arxiv_and_pubmed_queries_preserve_their_documented_differences(self):
        cases = [
            ("arxiv", "cool pavement", "search_query", 'all:"cool" AND all:"pavement"'),
            ("pubmed", "(sleep OR insomnia) AND exercise", "term", "(sleep OR insomnia) AND exercise"),
            ("github", "astropy in:name", "q", "astropy in:name"),
        ]
        for source, value, key, expected in cases:
            with self.subTest(source=source), patch("sprut_search.catalog_literature_indexes.time.sleep"):
                get = Mock(return_value=None)
                catalog_literature.execute(source, "search", value, 1, get)
                query = parse_qs(urlsplit(get.call_args.args[0]).query)
                self.assertEqual(query[key], [expected])
