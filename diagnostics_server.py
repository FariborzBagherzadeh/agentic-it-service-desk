from typing import Literal

from mcp.server.fastmcp import FastMCP

server = FastMCP("Service desk diagnostics", log_level="WARNING")

Service = Literal["expenses", "payroll"]


@server.tool()
def get_service_status(service: Service) -> dict[str, int | list[str]]:
    """Check current HTTP availability of a portal."""

    return {
        "http_code": 503 if service == "expenses" else 200
    }


@server.tool()
def get_recent_logs(service: Service) -> dict[str, int | list[str]]:
    """Inspect recent errors or warnings for the selected portal."""

    if service == "expenses":
        return {
            "logs": [
                "09:15 ERROR database connection pool exhausted",
                "09:16 ERROR failed to acquire connection after 5s",
            ]
        }

    return {
        "logs": [
            "09:16 INFO health check successful"
        ]
    }


@server.tool()
def get_deployment_history(
    service: Service,
) -> dict[str, int | list[str]]:
    """Check recent releases and configuration changes for a portal."""

    if service == "expenses":
        return {
            "changes": [
                "09:10 release 2.4 reduced pool limit from 40 to 8"
            ]
        }

    return {"changes": []}


if __name__ == "__main__":
    server.run(transport="stdio")