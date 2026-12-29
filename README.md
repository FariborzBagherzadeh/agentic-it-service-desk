
# Agentic IT Service Desk

An AI-powered IT incident investigation system that uses
LLM tool calling, LangGraph orchestration and the Model Context
Protocol (MCP) to investigate simulated service incidents and
coordinate human-approved recovery workflows.

The application combines autonomous diagnostic decisions with
deterministic execution controls, persistent workflow state and
an evaluation framework.

## Overview

IT support engineers frequently investigate application outages
by checking service availability, reviewing logs and inspecting
recent deployments.

This project explores how an AI agent can automate parts of
that investigation while preserving human control over
consequential operations.

The agent dynamically selects diagnostic tools, interprets
observations and generates structured incident reports.

All external services and recovery actions are simulated.

## Key Features

- Dynamic tool selection using OpenAI function calling
- Iterative agent execution with bounded tool usage
- Stateful workflow orchestration with LangGraph
- Independent MCP server exposing diagnostic capabilities
- Structured tool arguments and reports using Pydantic
- SQLite-backed workflow checkpointing
- Human-in-the-loop approval and workflow resumption
- Service-scoped diagnostic permissions
- Timeout handling and bounded retries
- Idempotent simulated recovery operations
- Agent evaluation using synthetic incident scenarios
- 22 automated tests

## Architecture

```mermaid
flowchart TD
    A[Support Ticket] --> B[LangGraph Workflow]
    B --> C[Investigation Agent]
    C <--> D[OpenAI Responses API]
    C --> E[Tool Validation]
    E --> F[MCP Client]
    F <-->|stdio| G[MCP Server]

    G --> H[Service Health]
    G --> I[Application Logs]
    G --> J[Deployment History]

    B --> K[Recovery Policy]
    K --> L[Human Approval]
    L --> M[Simulated Recovery]
    M --> N[Recovery Verification]

    B <--> O[(SQLite Checkpoints)]
```

## Agent Execution

The investigation agent follows an iterative action-observation
cycle.

At each iteration, the model can request an approved diagnostic
tool or produce a structured final report.

```mermaid
flowchart TD
    A[Receive Ticket] --> B[Model Decision]
    B -->|Tool Request| C[Validate Request]
    C -->|Accepted| D[Execute MCP Tool]
    D --> E[Record Observation]
    E --> B
    B -->|Final Response| F[Incident Report]
    C -->|Rejected| G[Escalation]
```

Execution is bounded to prevent repeated or excessive
tool requests.

## MCP Integration

The project implements a local MCP server and client using
the official Python MCP SDK.

The server exposes three read-only diagnostic tools.

| Tool                       | Purpose                                               |
| -------------------------- | ----------------------------------------------------- |
| `get_service_status`     | Check application availability                        |
| `get_recent_logs`        | Inspect recent application errors                     |
| `get_deployment_history` | Investigate recent releases and configuration changes |

The client discovers available tools at runtime, validates
their schemas and exposes approved capabilities to the model.

Communication uses the stdio transport.

Recovery operations remain within the human-controlled
workflow.

## Human-in-the-Loop Workflow

Consequential actions require explicit operator approval.

```mermaid
flowchart TD
    A[Investigate Incident] --> B{Recovery Eligible?}
    B -->|No| C[Report or Escalate]
    B -->|Yes| D[Propose Restart]
    D --> E[Persist and Pause]
    E --> F{Operator Decision}
    F -->|Rejected| G[End Without Action]
    F -->|Approved| H[Simulated Restart]
    H --> I[Verify Recovery]
    I --> J[Final Status]
```

LangGraph interrupts and SQLite checkpoints allow a pending
workflow to survive application termination and resume in
a separate process.

Each investigation uses an independent thread identifier.

## Technology Stack

| Technology     | Purpose                              |
| -------------- | ------------------------------------ |
| Python 3.12    | Application development              |
| OpenAI SDK     | Model inference and function calling |
| LangGraph      | Stateful workflow orchestration      |
| MCP Python SDK | External tool integration            |
| Pydantic       | Structured validation                |
| SQLite         | Persistent workflow state            |
| AnyIO          | Asynchronous MCP integration         |
| unittest       | Automated testing                    |
| uv             | Dependency management                |

## Getting Started

### Prerequisites

- Python 3.12
- uv
- Git
- OpenAI API key for live agent execution

The offline demonstration and automated tests do not require
an OpenAI API key.

### Installation

Clone the repository and enter the project directory.

```bash
git clone https://github.com/YOUR_USERNAME/agentic-it-service-desk.git
cd agentic-it-service-desk
```

Install the Python environment and dependencies.

```bash
uv python install 3.12
uv sync --locked
```

For live inference, create a `.env` file using `.env.example`
as a template.

```env
OPENAI_API_KEY=your_api_key
```

Never commit API credentials.

## Quick Start

### 1. Test MCP connectivity

```bash
uv run python diagnostics.py
```

This starts the local MCP server, discovers the available
tools and executes diagnostic operations without an LLM.

### 2. Run an offline approval demonstration

```bash
uv run python workflow.py demo INC-001
```

The simulated expense portal returns HTTP 503.

The workflow creates a recovery proposal and pauses for
operator approval.

Inspect the saved case.

```bash
uv run python workflow.py show INC-001
```

Approve the simulated restart.

```bash
uv run python workflow.py approve INC-001
```

Expected final state includes:

```json
{
  "status": "recovered",
  "observed": 200
}
```

### 3. Test rejection

```bash
uv run python workflow.py demo INC-002
uv run python workflow.py reject INC-002
```

The workflow terminates without executing the recovery action.

### 4. Run the investigation agent

```bash
uv run python main.py
```

Example ticket:

> The expense portal is unavailable. Investigate recent
> application errors and deployment changes.

The agent dynamically selects diagnostic tools and produces
a structured incident report.

### 5. Run a persistent AI investigation

```bash
uv run python workflow.py start INC-003 --service expenses
```

Provide the incident description when prompted.

The workflow can produce a report, request clarification,
escalate the incident or pause for human approval.

Use a new case ID for each investigation.

## Example Investigation

**Ticket**

The expense portal stopped working after a recent deployment.

**Available synthetic evidence**

| Observation        | Result                                     |
| ------------------ | ------------------------------------------ |
| Service health     | HTTP 503                                   |
| Application logs   | Database connection pool exhausted         |
| Deployment history | Connection pool limit reduced from 40 to 8 |

**Example structured report**

```json
{
  "outcome": "escalate",
  "summary": "The expense portal is unavailable and logs indicate connection pool exhaustion.",
  "hypothesis": "The recent reduction in connection pool capacity may have contributed to the outage.",
  "next_step": "Request an operator to review connection utilization and the recent configuration change."
}
```

The report separates observed evidence from a tentative
root-cause hypothesis.

## Reliability and Safety

The application enforces execution constraints independently
of model-generated instructions.

| Control               | Implementation                           |
| --------------------- | ---------------------------------------- |
| Tool permissions      | Explicit diagnostic allowlist            |
| Input validation      | Pydantic schemas                         |
| Output validation     | Structured MCP response checks           |
| Resource permissions  | Service-scoped workflow investigations   |
| Agent tool budget     | Maximum three diagnostic requests        |
| Duplicate detection   | Repeated identical requests are blocked  |
| MCP execution timeout | Five seconds per attempt                 |
| Retry policy          | One retry for diagnostic timeouts        |
| Human approval        | LangGraph interrupts                     |
| Persistent execution  | SQLite checkpoints                       |
| Idempotency           | Unique simulated restart record per case |
| Investigation failure | Escalation without automatic remediation |

## Evaluation

The project includes a deterministic agent evaluation
framework with ten synthetic benchmark scenarios.

The dataset covers:

- Single-tool investigations
- Multi-tool investigations
- Service identification
- Ambiguous tickets
- Unsupported services
- Escalation decisions

The evaluator records requested tools, successfully executed
operations, argument correctness, terminal outcomes, token
usage and investigation latency.

### Run a small benchmark

```bash
uv run python benchmark.py --live --limit 2
```

### Run the complete benchmark

```bash
uv run python benchmark.py --live
```

Live evaluation requires an OpenAI API key and incurs
inference costs.

Results are stored in timestamped JSON files.

### Evaluation Metrics

| Metric                   | Measurement                                      |
| ------------------------ | ------------------------------------------------ |
| Procedural task success  | Expected tools, arguments, execution and outcome |
| Tool selection accuracy  | Exact match of required tool names and counts    |
| Argument correctness     | Correct service arguments per request            |
| Additional tool requests | Requests beyond benchmark requirements           |
| Median latency           | Investigation execution time                     |
| Token consumption        | Recorded input and output tokens                 |
| Model requests           | Number of attempted inference calls              |

The benchmark permits different execution orders for
independent diagnostic operations.

Report factuality and root-cause quality require additional
semantic or human evaluation.

## Automated Testing

Run the complete test suite.

```bash
uv run python -m unittest -v
```

The implementation has 22 passing automated tests.

| Test category                       | Tests |
| ----------------------------------- | ----: |
| Agent execution and MCP integration |     9 |
| Persistent workflow and approval    |     4 |
| Reliability and permissions         |     5 |
| Benchmark evaluation                |     4 |
| Total                               |    22 |

Tests use simulated model responses and a local MCP server.
No paid model inference is required.

## Project Structure

| File                      | Responsibility                            |
| ------------------------- | ----------------------------------------- |
| `main.py`               | LangGraph investigation agent             |
| `workflow.py`           | Persistent incident and approval workflow |
| `diagnostics.py`        | MCP client and capability validation      |
| `diagnostics_server.py` | Simulated diagnostic MCP server           |
| `benchmark.py`          | Agent evaluation pipeline                 |
| `test_main.py`          | Agent and MCP integration tests           |
| `test_workflow.py`      | Checkpointing and approval tests          |
| `test_safety.py`        | Reliability and permission tests          |
| `test_benchmark.py`     | Evaluation framework tests                |

## Design Decisions

### Single-agent architecture

A single investigation agent handles the diagnostic workload.
Deterministic workflow nodes enforce validation, routing and
approval requirements.

### Local MCP server

The diagnostic capabilities run in a separate process and
are discovered through MCP. This keeps tool integration
independent from investigation orchestration.

### SQLite persistence

SQLite provides local durable execution without requiring
a separate database service.

### Controlled remediation

The model cannot directly execute the simulated restart.
Recovery eligibility and human approval are enforced by
the surrounding workflow.

## Limitations

- External services and remediation effects are simulated.
- The approval demonstration assumes a trusted local operator.
- Investigation checkpoints persist the outer case workflow.
- Individual model-driven diagnostic steps are not checkpointed.
- The benchmark contains ten synthetic scenarios.
- Automated evaluation does not establish factual correctness
  of every generated statement.
- Recovery verification reads case-specific simulated state.

## Future Improvements

- Independent monitoring-based recovery verification
- Larger held-out evaluation datasets
- Semantic evaluation of incident reports
- Role-based authorization for operators
- End-to-end token and execution cost budgets
