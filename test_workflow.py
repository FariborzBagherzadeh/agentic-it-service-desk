import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow import (
    Command,
    SqliteSaver,
    build,
    restart_once,
)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()

        self.addCleanup(tmp.cleanup)

        self.db = str(
            Path(tmp.name) / "test.sqlite3"
        )

    def invoke(
        self,
        case,
        decision=None,
        service="expenses",
    ):
        with SqliteSaver.from_conn_string(
            self.db
        ) as saver:
            graph = build(
                self.db,
                saver,
            )

            config = {
                "configurable": {
                    "thread_id": case
                }
            }

            data = (
                Command(resume=decision)
                if decision
                else {
                    "case_id": case,
                    "demo": True,
                    "service": service,
                    "ticket": "test",
                }
            )

            graph.invoke(data, config)

            return graph.get_state(config)

    def test_persistence(self):
        self.assertTrue(
            self.invoke("a").interrupts
        )

        self.assertEqual(
            self.invoke(
                "a",
                "approve",
            ).values["observed"],
            200,
        )

        self.assertFalse(
            restart_once(self.db, "a")
        )

    def test_reject(self):
        self.invoke("b")

        with patch("workflow.restart_once") as action:
            self.assertEqual(
                self.invoke(
                    "b",
                    "reject",
                ).values["status"],
                "rejected",
            )

            action.assert_not_called()

    def test_healthy(self):
        snapshot = self.invoke(
            "c",
            service="payroll",
        )

        self.assertEqual(
            snapshot.values["status"],
            "reported",
        )

        self.assertFalse(
            snapshot.interrupts
        )

    def test_failed_recovery(self):
        self.invoke("d")

        with patch(
            "workflow.restart_once",
            return_value=False,
        ):
            self.assertEqual(
                self.invoke(
                    "d",
                    "approve",
                ).values["status"],
                "escalated",
            )