import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from diagnostics import diagnostics
from main import Report, build_graph, initial_state, run


def request(name, service="expenses"):
    call = SimpleNamespace(
        type="function_call",
        name=name,
        call_id=name,
        arguments=json.dumps(
            {"service": service}
        ),
    )

    return SimpleNamespace(
        status="completed",
        output=[call],
    )


def finish(outcome):
    report = Report(
        outcome=outcome,
        summary="Example",
        hypothesis=None,
        next_step="Review evidence",
    )

    return SimpleNamespace(
        status="completed",
        output=[],
        output_parsed=report,
    )


class LoopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.desk = cls.enterClassContext(
            diagnostics()
        )

    def test_discovery(self):
        self.assertEqual(
            {
                tool["name"]
                for tool in self.desk.tools
            },
            {
                "get_service_status",
                "get_recent_logs",
                "get_deployment_history",
            },
        )

        self.assertEqual(
            self.desk.call(
                "get_service_status",
                "payroll",
            ),
            {"http_code": 200},
        )

    def test_no_restart(self):
        with self.assertRaises(ValueError):
            self.desk.call(
                "restart",
                "expenses",
            )

    def simulate(self, *responses, budget=3):
        self.client = Mock()

        self.client.responses.parse.side_effect = responses

        return run(
            self.client,
            "Synthetic ticket",
            budget,
            self.desk,
        )

    def test_investigation(self):
        names = [
            "get_service_status",
            "get_recent_logs",
            "get_deployment_history",
        ]

        result = self.simulate(
            *(request(name) for name in names),
            finish("report"),
        )

        self.assertEqual(
            result.outcome,
            "report",
        )

        history = (
            self.client.responses.parse
            .call_args.kwargs["input"]
        )

        self.assertEqual(
            [
                item["call_id"]
                for item in history[2::2]
            ],
            names,
        )

        self.assertEqual(
            json.loads(
                history[2]["output"]
            )["http_code"],
            503,
        )

    def test_clarify(self):
        self.assertEqual(
            self.simulate(
                finish("clarify")
            ).outcome,
            "clarify",
        )

    def test_repeat(self):
        call = request("get_service_status")

        self.assertIn(
            "Repeated",
            self.simulate(call, call).summary,
        )

    def test_budget(self):
        result = self.simulate(
            request("get_service_status"),
            request("get_recent_logs"),
            budget=1,
        )

        self.assertIn(
            "budget",
            result.summary,
        )

    def test_unknown(self):
        self.assertIn(
            "Unexpected",
            self.simulate(
                request("restart")
            ).summary,
        )

    def test_invalid_args(self):
        result = self.simulate(
            request(
                "get_service_status",
                "unknown",
            )
        )

        self.assertIn(
            "Invalid",
            result.summary,
        )

    def test_graph_routes(self):
        client = Mock()

        graph = build_graph(
            client,
            self.desk,
        )

        scenarios = [
            (
                [finish("clarify")],
                ["decide"],
            ),
            (
                [request("restart")],
                ["decide", "validate"],
            ),
            (
                [
                    request("get_service_status"),
                    finish("report"),
                ],
                [
                    "decide",
                    "validate",
                    "execute",
                    "decide",
                ],
            ),
        ]

        for replies, expected in scenarios:
            with self.subTest(path=expected):
                client.responses.parse.side_effect = replies

                events = graph.stream(
                    initial_state("Ticket"),
                    stream_mode="updates",
                )

                self.assertEqual(
                    [
                        next(iter(event))
                        for event in events
                    ],
                    expected,
                )