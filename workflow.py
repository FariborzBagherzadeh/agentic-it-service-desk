"""One local operator, one isolated simulator per ticket."""

import argparse
import json
import sqlite3
from contextlib import closing
from typing import TypedDict

from dotenv import load_dotenv
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from openai import OpenAI

from diagnostics import diagnostics
from main import escalate, run

DB = "desk.sqlite3"


class Case(TypedDict, total=False):
    case_id: str
    service: str
    ticket: str
    demo: bool
    findings: dict
    proposal: dict
    status: str
    observed: int | None


def investigate(s: Case):
    service = s["service"]
    code = None

    try:
        with diagnostics(scope=service) as desk:
            if s["demo"]:
                findings = {
                    "outcome": "report",
                    "summary": "Offline MCP check.",
                }

            else:
                findings = run(
                    OpenAI(
                        timeout=30,
                        max_retries=0,
                    ),
                    (
                        f"Investigate {service} only. "
                        f"Ticket: {s['ticket']}"
                    ),
                    desk=desk,
                ).model_dump()

            if findings["outcome"] == "report":
                code = desk.call(
                    "get_service_status",
                    service,
                )["http_code"]

    except Exception as exc:
        findings = escalate(
            f"Investigation failed ({type(exc).__name__})."
        ).model_dump()

        code = None

    update = {
        "findings": findings,
        "observed": code,
        "status": "reported",
    }

    if findings["outcome"] == "clarify":
        update["status"] = "clarify"

    elif findings["outcome"] == "escalate":
        update["status"] = "escalated"

    elif code == 503 and service == "expenses":
        update["status"] = "waiting"

        update["proposal"] = {
            "case_id": s["case_id"],
            "action": "simulated restart",
            "service": service,
            "reason": "HTTP 503. Temporary mitigation only.",
        }

    elif code != 200:
        update["status"] = "escalated"

    return update


def review(s: Case):
    decision = interrupt(s["proposal"])

    return {
        "status": (
            "approved"
            if decision == "approve"
            else "rejected"
        )
    }


def restart_once(db, case_id):
    with closing(sqlite3.connect(db)) as conn, conn:
        with closing(conn.cursor()) as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS restarts (
                    case_id TEXT PRIMARY KEY,
                    http_code INTEGER
                )
                """
            )

            cursor.execute(
                """
                INSERT OR IGNORE INTO restarts
                VALUES (?, 200)
                """,
                (case_id,),
            )

            return cursor.rowcount == 1


def build(db, saver):
    with closing(sqlite3.connect(db)) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS restarts (
                case_id TEXT PRIMARY KEY,
                http_code INTEGER
            )
            """
        )

    def restart(s: Case):
        if (
            s["status"] != "approved"
            or s["service"] != "expenses"
        ):
            return {"status": "escalated"}

        restart_once(db, s["case_id"])

        return {"status": "executed"}

    def verify(s: Case):
        with closing(sqlite3.connect(db)) as conn:
            row = conn.execute(
                """
                SELECT http_code
                FROM restarts
                WHERE case_id = ?
                """,
                (s["case_id"],),
            ).fetchone()

        code = row[0] if row else 503

        return {
            "observed": code,
            "status": (
                "recovered"
                if code == 200
                else "escalated"
            ),
        }

    graph = StateGraph(Case)

    for node in (
        investigate,
        review,
        restart,
        verify,
    ):
        graph.add_node(node)

    graph.add_edge(START, "investigate")

    graph.add_conditional_edges(
        "investigate",
        lambda s: s["status"] == "waiting",
        {
            True: "review",
            False: END,
        },
    )

    graph.add_conditional_edges(
        "review",
        lambda s: s["status"] == "approved",
        {
            True: "restart",
            False: END,
        },
    )

    graph.add_conditional_edges(
        "restart",
        lambda s: s["status"] == "executed",
        {
            True: "verify",
            False: END,
        },
    )

    graph.add_edge("verify", END)

    return graph.compile(checkpointer=saver)


def cli():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "command",
        choices=[
            "demo",
            "start",
            "show",
            "approve",
            "reject",
        ],
    )

    parser.add_argument("case_id")

    parser.add_argument(
        "--service",
        choices=["expenses", "payroll"],
        default="expenses",
    )

    args = parser.parse_args()

    load_dotenv()

    config = {
        "configurable": {
            "thread_id": args.case_id
        }
    }

    with SqliteSaver.from_conn_string(DB) as saver:
        graph = build(DB, saver)

        snapshot = graph.get_state(config)

        if args.command in ("demo", "start"):
            if snapshot.values:
                parser.error(
                    "Case already exists. Choose a new ID."
                )

            demo = args.command == "demo"

            ticket = (
                f"Check {args.service} availability"
                if demo
                else input("Ticket: ")
            )

            graph.invoke(
                {
                    "case_id": args.case_id,
                    "service": args.service,
                    "ticket": ticket,
                    "demo": demo,
                },
                config,
            )

        elif not snapshot.values:
            parser.error("Unknown case.")

        elif args.command in ("approve", "reject"):
            if (
                snapshot.next != ("review",)
                or not snapshot.interrupts
            ):
                parser.error("No approval pending.")

            graph.invoke(
                Command(resume=args.command),
                config,
            )

        print(
            json.dumps(
                graph.get_state(config).values,
                indent=2,
            )
        )


if __name__ == "__main__":
    cli()