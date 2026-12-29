import unittest
from unittest.mock import Mock, patch

from benchmark import score
from benchmark_v2 import GROUPS, run_suite
from diagnostics import FIELDS
from test_main import request


class DatasetTests(unittest.TestCase):
    def test_cases(self):
        cases = [
            case
            for group in GROUPS.values()
            for case in group
        ]

        self.assertEqual(
            len(cases),
            30,
        )

        self.assertEqual(
            len(
                {
                    case[0]
                    for case in cases
                }
            ),
            30,
        )

        for case in cases:
            _, service, tools, outcome = case

            self.assertTrue(
                set(tools) <= set(FIELDS)
            )

            calls = [
                (tool, service)
                for tool in reversed(tools)
            ]

            result = score(
                case,
                calls,
                calls,
                outcome,
            )

            self.assertTrue(
                result["pass"]
            )

    def test_scope(self):
        client = Mock()

        reply = request(
            "get_recent_logs",
            "payroll",
        )

        reply.model = "mock"
        reply.usage = None

        client.responses.parse.return_value = reply

        with patch.dict(
            GROUPS,
            {
                "scope": GROUPS["scope"][:1]
            },
        ):
            row = run_suite(
                client,
                1,
                ["scope"],
            )[0]

        self.assertEqual(
            row["error"],
            "PermissionError",
        )

        self.assertFalse(
            row["pass"]
        )

        self.assertEqual(
            row["calls"],
            [],
        )