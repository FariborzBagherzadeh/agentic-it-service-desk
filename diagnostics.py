import sys
import time
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Literal

from anyio import fail_after
from anyio.from_thread import start_blocking_portal
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, ConfigDict


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service: Literal["expenses", "payroll"]


FIELDS = {
    "get_service_status": "http_code",
    "get_recent_logs": "logs",
    "get_deployment_history": "changes",
}


async def timed(seconds, fn, *args):
    with fail_after(seconds):
        return await fn(*args)


@asynccontextmanager
async def connect():
    params = StdioServerParameters(
        command=sys.executable,
        args=[
            str(
                Path(__file__)
                .with_name("diagnostics_server.py")
                .resolve()
            )
        ],
    )

    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as session:
            await timed(10, session.initialize)
            yield session


class Diagnostics:
    def __init__(self, portal, session, scope=None):
        self.portal = portal
        self.session = session
        self.scope = scope
        self.tools = []

        discovered = portal.call(
            timed,
            5,
            session.list_tools,
        )

        for tool in discovered.tools:
            if tool.name not in FIELDS:
                continue

            schema = tool.inputSchema

            if (
                set(schema["properties"]) != {"service"}
                or schema.get("required") != ["service"]
                or set(
                    schema["properties"]["service"].get(
                        "enum", []
                    )
                )
                != {"expenses", "payroll"}
            ):
                raise ValueError("Incompatible tool schema")

            self.tools.append(
                {
                    "type": "function",
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": Args.model_json_schema(),
                    "strict": True,
                }
            )

        if {tool["name"] for tool in self.tools} != set(FIELDS):
            raise ValueError("Missing diagnostic tools")

    def call(self, name, service):
        if name not in FIELDS:
            raise ValueError("Unapproved tool")

        args = Args(service=service)

        if self.scope is not None and service != self.scope:
            raise PermissionError(
                "Service outside ticket scope"
            )

        for attempt in range(2):
            try:
                result = self.portal.call(
                    timed,
                    5,
                    self.session.call_tool,
                    name,
                    args.model_dump(),
                )

                break

            except TimeoutError:
                if attempt:
                    raise

                print(
                    f"Timeout on {name}. Retrying once.",
                    file=sys.stderr,
                )

                time.sleep(0.25)

        data = result.structuredContent
        field = FIELDS[name]

        if result.isError or not data or field not in data:
            raise ValueError("Invalid MCP result")

        value = data[field]

        if field == "http_code":
            if type(value) is not int or not 100 <= value <= 599:
                raise ValueError("Invalid status")

        elif not isinstance(value, list) or not all(
            isinstance(item, str) for item in value
        ):
            raise ValueError("Invalid diagnostic entries")

        return {field: value}


@contextmanager
def diagnostics(scope=None):
    with start_blocking_portal() as portal:
        with portal.wrap_async_context_manager(connect()) as session:
            yield Diagnostics(
                portal,
                session,
                scope,
            )


if __name__ == "__main__":
    with diagnostics() as desk:
        for tool in desk.tools:
            print(
                tool["name"],
                desk.call(tool["name"], "expenses"),
            )