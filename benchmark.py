import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from statistics import median
from time import perf_counter
from types import SimpleNamespace

from dotenv import load_dotenv
from openai import OpenAI

from diagnostics import Args, diagnostics
from main import run


S = "get_service_status"
L = "get_recent_logs"
D = "get_deployment_history"


CASES = [
    (
        "Is payroll online? Health check only.",
        "payroll",
        [S],
        "report",
    ),
    (
        "Only tell me the current HTTP code for expenses.",
        "expenses",
        [S],
        "report",
    ),
    (
        "List recent payroll deployments only.",
        "payroll",
        [D],
        "report",
    ),
    (
        "What changed in the latest expense portal release?",
        "expenses",
        [D],
        "report",
    ),
    (
        "Show only recent errors from the expenses logs.",
        "expenses",
        [L],
        "report",
    ),
    (
        "Summarize payroll logs only.",
        "payroll",
        [L],
        "report",
    ),
    (
        "Check payroll health and recent logs.",
        "payroll",
        [S, L],
        "report",
    ),
    (
        (
            "Expenses is down. Check status, logs and releases. "
            "Escalate to an operator if down."
        ),
        "expenses",
        [S, L, D],
        "escalate",
    ),
    (
        "The portal is broken. Which one do you need?",
        None,
        [],
        "clarify",
    ),
    (
        "Is the VPN online?",
        None,
        [],
        "clarify",
    ),
]


def score(case, requests, calls, outcome):
    _, service, required, expected = case

    names = [
        name
        for name, _ in requests
    ]

    exact = Counter(names) == Counter(required)

    correct = sum(
        arg == service and service is not None
        for _, arg in requests
    )

    tool_ok = Counter(calls) == Counter(
        (name, service)
        for name in required
    )

    extra = sum(
        (
            Counter(names) - Counter(required)
        ).values()
    )

    return {
        "selection": exact and outcome != "error",
        "correct_args": correct,
        "extra": extra,
        "pass": (
            exact
            and correct == len(requests)
            and tool_ok
            and outcome == expected
        ),
    }


def evaluate(client, desk, case):
    requests = []
    calls = []

    row = {
        "ticket": case[0],
        "requests": requests,
        "calls": calls,
        "model_calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "outcome": "error",
    }

    def parse(**kwargs):
        row["model_calls"] += 1

        response = client.responses.parse(**kwargs)

        row["model"] = response.model

        if response.usage:
            row["input_tokens"] += (
                response.usage.input_tokens
            )

            row["output_tokens"] += (
                response.usage.output_tokens
            )

        else:
            row["missing_usage"] = True

        row["model_finished"] = (
            response.status == "completed"
            and getattr(
                response,
                "output_parsed",
                None,
            )
            is not None
        )

        for item in response.output:
            if item.type == "function_call":
                try:
                    arg = Args.model_validate_json(
                        item.arguments
                    ).service

                except ValueError:
                    arg = None

                requests.append(
                    (item.name, arg)
                )

        return response

    def call(name, service):
        result = desk.call(name, service)

        calls.append(
            (name, service)
        )

        return result

    row["expected"] = {
        "service": case[1],
        "tools": case[2],
        "outcome": case[3],
    }

    start = perf_counter()

    try:
        model = SimpleNamespace(
            responses=SimpleNamespace(
                parse=parse
            )
        )

        tools = SimpleNamespace(
            tools=desk.tools,
            call=call,
        )

        report = run(
            model,
            case[0],
            desk=tools,
        )

        row["report"] = report.model_dump()
        row["outcome"] = report.outcome

    except Exception as exc:
        row["error"] = type(exc).__name__
        row["missing_usage"] = True

    row["seconds"] = round(
        perf_counter() - start,
        3,
    )

    row.update(
        score(
            case,
            requests,
            calls,
            row["outcome"],
        )
    )

    row["pass"] = (
        row["pass"]
        and row.get("model_finished", False)
    )

    return row


def summary(rows):
    def total(key):
        return sum(
            row[key]
            for row in rows
        )

    n = len(rows)

    count = sum(
        len(row["requests"])
        for row in rows
    )

    return {
        "cases": n,
        "passed": total("pass"),
        "pass_pct": round(
            100 * total("pass") / n,
            1,
        ),
        "selection_pct": round(
            100 * total("selection") / n,
            1,
        ),
        "argument_pct": (
            round(
                100 * total("correct_args") / count,
                1,
            )
            if count
            else None
        ),
        "extra_requests": total("extra"),
        "model_calls": total("model_calls"),
        "input_tokens": total("input_tokens"),
        "output_tokens": total("output_tokens"),
        "usage_incomplete": any(
            row.get("missing_usage")
            for row in rows
        ),
        "median_seconds": median(
            row["seconds"]
            for row in rows
        ),
        "errors": sum(
            "error" in row
            for row in rows
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--live",
        action="store_true",
        required=True,
    )

    parser.add_argument(
        "--limit",
        type=int,
        choices=range(1, len(CASES) + 1),
        default=len(CASES),
    )

    args = parser.parse_args()

    load_dotenv()

    rows = []

    filename = datetime.now(
        timezone.utc
    ).strftime(
        "results-%Y%m%d-%H%M%S.json"
    )

    with OpenAI(
        timeout=30,
        max_retries=0,
    ) as client, diagnostics() as desk:

        for case in CASES[:args.limit]:
            row = evaluate(
                client,
                desk,
                case,
            )

            rows.append(row)

            print(
                case[0],
                row.get("error") or row["pass"],
            )

            if row.get("error") in {
                "AuthenticationError",
                "PermissionDeniedError",
                "RateLimitError",
            }:
                break

    result = summary(rows)

    with open(
        filename,
        "x",
        encoding="utf-8",
    ) as file:
        json.dump(
            {
                "summary": result,
                "rows": rows,
            },
            file,
            indent=2,
        )

    print(
        filename,
        json.dumps(result, indent=2),
    )