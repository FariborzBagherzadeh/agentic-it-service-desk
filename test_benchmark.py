import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from benchmark import (
    CASES,
    S,
    evaluate,
    score,
    summary,
)
from diagnostics import diagnostics
from test_main import finish, request


class BenchmarkTests(unittest.TestCase):
    def test_wrong_service(self):
        bad = [
            (S, "expenses")
        ]

        result = score(
            CASES[0],
            bad,
            bad,
            "report",
        )

        self.assertTrue(
            result["selection"]
        )

        self.assertFalse(
            result["pass"]
        )

        self.assertEqual(
            result["correct_args"],
            0,
        )

    def test_extra(self):
        calls = [
            (S, "payroll")
        ] * 2

        result = score(
            CASES[0],
            calls,
            calls[:1],
            "report",
        )

        self.assertEqual(
            result["extra"],
            1,
        )

        self.assertFalse(
            result["pass"]
        )

    def test_missing_execution(self):
        result = score(
            CASES[0],
            [(S, "payroll")],
            [],
            "report",
        )

        self.assertFalse(
            result["pass"]
        )

    def test_offline(self):
        client = Mock()

        replies = [
            request(S, "payroll"),
            finish("report"),
            finish("clarify"),
        ]

        for reply in replies:
            reply.model = "mock"

            reply.usage = SimpleNamespace(
                input_tokens=10,
                output_tokens=5,
            )

        client.responses.parse.side_effect = replies

        with diagnostics() as desk:
            rows = [
                evaluate(
                    client,
                    desk,
                    case,
                )
                for case in (
                    CASES[0],
                    CASES[-1],
                )
            ]

        result = summary(rows)

        self.assertEqual(
            result["passed"],
            2,
        )

        self.assertEqual(
            result["input_tokens"],
            30,
        )

        self.assertEqual(
            result["output_tokens"],
            15,
        )

        self.assertIsNone(
            summary(
                rows[1:]
            )["argument_pct"]
        )