import unittest
from unittest.mock import Mock, patch

import anyio

from diagnostics import Args, Diagnostics, FIELDS, timed
from workflow import investigate


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.portal = Mock()

        self.portal.call.return_value.tools = [
            Mock(
                inputSchema=Args.model_json_schema(),
                description=name,
            )
            for name in FIELDS
        ]

        for tool, name in zip(
            self.portal.call.return_value.tools,
            FIELDS,
        ):
            tool.name = name

        self.desk = Diagnostics(
            self.portal,
            Mock(),
            "expenses",
        )

        self.portal.reset_mock()

    def test_deadline(self):
        with self.assertRaises(TimeoutError):
            anyio.run(
                timed,
                0.01,
                anyio.sleep,
                1,
            )

    def test_scope(self):
        with self.assertRaises(PermissionError):
            self.desk.call(
                "get_service_status",
                "payroll",
            )

        self.portal.call.assert_not_called()

    def test_retry(self):
        successful_result = Mock(
            isError=False,
            structuredContent={
                "http_code": 200
            },
        )

        self.portal.call.side_effect = [
            TimeoutError(),
            successful_result,
        ]

        result = self.desk.call(
            "get_service_status",
            "expenses",
        )

        self.assertEqual(
            result["http_code"],
            200,
        )

        self.assertEqual(
            self.portal.call.call_count,
            2,
        )

    def test_exhaustion(self):
        self.portal.call.side_effect = TimeoutError()

        with patch("workflow.diagnostics") as session:
            session.return_value.__enter__.return_value = (
                self.desk
            )

            state = investigate(
                {
                    "demo": True,
                    "service": "expenses",
                    "case_id": "x",
                }
            )

        self.assertEqual(
            self.portal.call.call_count,
            2,
        )

        self.assertEqual(
            state["status"],
            "escalated",
        )

        self.assertIsNone(
            state["observed"]
        )

        self.assertNotIn(
            "proposal",
            state,
        )

    def test_bad_output(self):
        self.portal.call.return_value = Mock(
            isError=False,
            structuredContent={
                "http_code": "503"
            },
        )

        with self.assertRaises(ValueError):
            self.desk.call(
                "get_service_status",
                "expenses",
            )

        self.assertEqual(
            self.portal.call.call_count,
            1,
        )