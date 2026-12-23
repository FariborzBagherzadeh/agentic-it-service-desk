import json
from typing import Literal, cast

from dotenv import load_dotenv
from openai import OpenAI
from openai.types.responses import FunctionToolParam, ResponseInputParam
from pydantic import BaseModel, ConfigDict


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service: Literal["expenses", "payroll"]
    
def get_service_status(args: Args) -> dict:
    codes = {
        "expenses": 503,
        "payroll": 200,
    }

    return {
        "service": args.service,
        "http_code": codes[args.service],
    }
    
tool: FunctionToolParam = {
    "type": "function",
    "name": "get_service_status",
    "description": (
        "Check expense or payroll portal availability."
    ),
    "parameters": Args.model_json_schema(),
    "strict": True,
}

class Report(BaseModel):
    summary: str
    next_step: str
    
    
def run(client: OpenAI, ticket: str):
    history: ResponseInputParam = [
        {
            "role": "user",
            "content": ticket,
        }
    ]

    first = client.responses.create(
        model="gpt-4.1-mini",
        input=history,
        instructions=(
            "Check availability for a clearly identified "
            "supported portal. Otherwise ask for clarification."
        ),
        tools=[tool],
        tool_choice="auto",
        parallel_tool_calls=False,
        store=False,
    )
    
    calls = [
        item
        for item in first.output
        if item.type == "function_call"
    ]

    if not calls:
        print(first.output_text or first.status)
        return

    if len(calls) != 1 or calls[0].name != tool["name"]:
        raise ValueError("Unexpected tool request")

    call = calls[0]

    args = Args.model_validate_json(call.arguments)

    print("Tool selected:", call.name)
    print("Arguments:", args.model_dump())

    result = get_service_status(args)

    print("Tool result:", result)
    
    history.extend(cast(ResponseInputParam, first.output))

    history.append(
        {
            "type": "function_call_output",
            "call_id": call.call_id,
            "output": json.dumps(result),
        }
    )
    final = client.responses.parse(
        model="gpt-4.1-mini",
        input=history,
        instructions=(
            "Describe the observed HTTP status and suggest "
            "one diagnostic step. Do not infer a root cause."
        ),
        text_format=Report,
        store=False,
    )

    if final.output_parsed is None:
        raise RuntimeError("No structured report returned")

    print("\nIncident Report:")
    print(final.output_parsed.model_dump_json(indent=2))
    
if __name__ == "__main__":
    load_dotenv()

    client = OpenAI()

    ticket = input("Ticket: ")

    run(client, ticket)