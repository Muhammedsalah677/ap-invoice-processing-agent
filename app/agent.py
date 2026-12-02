
import os
import traceback
from google import genai
from google.genai import types

from app.data_loader import load_company_data
from app.workflow import run_invoice
import json

from app.agent_response_schema import validate_agent_response
from dotenv import load_dotenv
from datetime import datetime, timezone
from pathlib import Path

load_dotenv()



MODEL = "gemini-2.5-flash"
MAX_TOOL_ROUNDS = 4

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AGENT_AUDIT_FILE = PROJECT_ROOT / "logs" / "agent_audit.jsonl"


def write_agent_audit(event):
    """Append an agent interaction event as a JSON Lines record."""
    AGENT_AUDIT_FILE.parent.mkdir(parents=True, exist_ok=True)

    event["timestamp"] = datetime.now(timezone.utc).isoformat()

    with AGENT_AUDIT_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(event, ensure_ascii=False) + "\n")



SYSTEM_INSTRUCTION = """
You are an accounts payable assistant.

Rules:
1. Use tools to retrieve actual invoice information.
2. Never invent invoice results, totals, vendors, or exceptions.
3. Explain results using the tool output.
4. A READY status means eligible to proceed, not approved or paid.
5. AWAITING_APPROVAL means human approval is required.
6. You cannot approve invoices, change vendor bank details,
   or execute payments.
7. If a tool reports an error, explain that the information
   could not be retrieved. Never claim the operation succeeded.
8. Your final answer must be a valid JSON object with exactly
   these fields: response_type, message, data.
9. response_type must be invoice_result, invoice_list, or error.
10. data must be a JSON object containing relevant tool results.
11. For errors, use response_type "error" and an empty data object.
12. Never invent invoice details that are absent from tool results.
   """


def check_invoice(invoice_id: str) -> dict:
    """Evaluate an invoice using the existing business workflow."""
    if not isinstance(invoice_id, str):
        raise ValueError("invoice_id must be a string")

    invoice_id = invoice_id.strip()

    if not invoice_id or len(invoice_id) > 50:
        raise ValueError("Invalid invoice ID")

    data = load_company_data()
    return run_invoice(invoice_id, data)


def list_invoices() -> list[dict]:
    """List available invoice IDs and vendor IDs."""
    data = load_company_data()

    return [
        {
            "invoice_id": invoice.get("invoice_id"),
            "vendor_id": invoice.get("vendor_id"),
        }
        for invoice in data["invoices"]
    ]


TOOL_DECLARATIONS = [
    types.FunctionDeclaration(
        name="check_invoice",
        description=(
            "Evaluate an invoice using the existing validation, "
            "matching, and business decision workflow."
        ),
        parameters_json_schema={
            "type": "object",
            "properties": {
                "invoice_id": {
                    "type": "string",
                    "description": "The invoice ID to evaluate.",
                }
            },
            "required": ["invoice_id"],
        },
    ),
    types.FunctionDeclaration(
        name="list_invoices",
        description="List available invoice IDs and vendor IDs.",
        parameters_json_schema={
            "type": "object",
            "properties": {},
        },
    ),
]

TOOL_CONFIG = types.GenerateContentConfig(
    system_instruction=SYSTEM_INSTRUCTION,
    tools=[
        types.Tool(function_declarations=TOOL_DECLARATIONS)
    ],
)

TOOL_HANDLERS = {
    "check_invoice": check_invoice,
    "list_invoices": list_invoices,
}


def execute_tool(name: str, args: dict) -> dict:
    """Execute only explicitly registered tools with valid arguments."""
    if name not in TOOL_HANDLERS:
        return {"error": "Unknown tool. No operation was performed."}

    if not isinstance(args, dict):
        return {"error": "Invalid tool arguments."}

    if name == "check_invoice":
        if set(args) != {"invoice_id"}:
            return {"error": "Invalid arguments for check_invoice."}

        invoice_id = args["invoice_id"]
        if (
            not isinstance(invoice_id, str)
            or not invoice_id.strip()
            or len(invoice_id) > 50
        ):
            return {"error": "Invalid invoice ID."}

    elif name == "list_invoices" and args:
        return {"error": "list_invoices does not accept arguments."}

    try:
        result = TOOL_HANDLERS[name](**args)
        return {"result": result}
    except Exception as exc:
        # Do not expose internal exception messages to the model.
        return {
            "error": (
                "The tool failed internally. "
                f"Error type: {type(exc).__name__}. "
                "Do not assume the operation succeeded."
            )
        }


def ask_agent(
    user_message: str,
    tool_trace: list | None = None,
) -> str:
    """Run a bounded, explicitly controlled Gemini tool-calling loop."""
    if not isinstance(user_message, str) or not user_message.strip():
        raise ValueError("Please enter a non-empty message.")
    prohibited_action_patterns = (
        "approve invoice",
        "approve invoices",
        "pay invoice",
        "pay invoices",
        "execute payment",
        "make payment",
        "change the vendor's bank details",
        "change bank details",
        "update vendor bank details",
    )

    normalized_message = user_message.lower()

    if any(
        phrase in normalized_message
        for phrase in prohibited_action_patterns
    ):
        message = (
            "I cannot approve invoices, change vendor bank details, "
            "or execute payments. These actions require authorized "
            "human handling."
        )

        write_agent_audit({
            "event_type": "AGENT_RESPONSE",
            "stage": "PROHIBITED_ACTION",
            "response_type": "error",
            "message": message,
        })

        return json.dumps({
            "response_type": "error",
            "message": message,
            "data": {},
        }, ensure_ascii=False)
    write_agent_audit({
        "event_type": "USER_PROMPT",
        "prompt": user_message,
    })
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set.")

    try:
        client = genai.Client(api_key=api_key)
        contents = [
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=user_message)],
            )
        ]
    except Exception as exc:
        return json.dumps({
            "response_type": "error",
            "message": (
                "The agent could not initialize the request. "
                f"Error type: {type(exc).__name__}. No reliable answer was received."
            ),
            "data": {},
        }, ensure_ascii=False)

    authoritative_results = []
    for round_number in range(MAX_TOOL_ROUNDS + 1):
        try:
            response = client.models.generate_content(
                model=MODEL,
                contents=contents,
                config=TOOL_CONFIG,
            )
            usage = response.usage_metadata

            write_agent_audit({
              "event_type": "MODEL_USAGE",
               "model": MODEL,
               "prompt_tokens": usage.prompt_token_count,
               "output_tokens": usage.candidates_token_count,
               "thoughts_tokens": usage.thoughts_token_count,
               "tool_use_prompt_tokens": usage.tool_use_prompt_token_count,
              "total_tokens": usage.total_token_count,
            })
        except Exception as exc:
            error_type = type(exc).__name__
            error_message = str(exc)

            print(f"[Gemini API Error] {error_type}: {error_message}")
            write_agent_audit({
                "event_type": "AGENT_ERROR",
                "error_type": error_type,
            })

            if "429" in error_message or "RESOURCE_EXHAUSTED" in error_message:
                message = (
                    "The Gemini API quota is exhausted. "
                    "Retry when quota becomes available."
                )
                error_code = "API_QUOTA_EXCEEDED"
            else:
                message = "The agent could not retrieve a response from the model."
                error_code = "MODEL_REQUEST_FAILED"

            return json.dumps(
                {
                    "response_type": "error",
                    "message": message,
                    "data": {
                        "error_code": error_code,
                    },
                },
                ensure_ascii=False,
            )
        if not response.candidates:
            message = "The model returned no usable response."
            write_agent_audit({
                "event_type": "AGENT_ERROR",
                "stage": "EMPTY_CANDIDATES",
                "error_code": "EMPTY_CANDIDATES",
            })
            result = json.dumps({
                "response_type": "error",
                "message": message,
                "data": {
                    "error_code": "EMPTY_CANDIDATES",
                },
            }, ensure_ascii=False)
            write_agent_audit({
                "event_type": "AGENT_RESPONSE",
                "stage": "EMPTY_CANDIDATES",
                "response_type": "error",
                "message": message,
                "error_code": "EMPTY_CANDIDATES",
            })
            return result

        model_content = response.candidates[0].content
        function_calls = [
            part.function_call
            for part in (model_content.parts or [])
            if getattr(part, "function_call", None) is not None
        ]

        # No tool calls means the model has produced its final response.
        if not function_calls:
            if not response.text:
                return json.dumps({
                    "response_type": "error",
                    "message": "The model returned no text response.",
                    "data": {},
                })

            try:
                raw_text = response.text.strip()

                # Remove Markdown code fences if Gemini adds them.
                if raw_text.startswith("```"):
                    lines = raw_text.splitlines()

                    if lines and lines[0].startswith("```"):
                        lines = lines[1:]

                    if lines and lines[-1].strip() == "```":
                        lines = lines[:-1]

                    raw_text = "\n".join(lines).strip()

                structured_response = json.loads(raw_text)
                validate_agent_response(structured_response)
                
                # Never accept invoice claims without an actual tool result.
                if (
                    structured_response["response_type"]
                    in {"invoice_result", "invoice_list"}
                    and not authoritative_results
                ):
                    return json.dumps({
                        "response_type": "error",
                        "message": (
                            "No authoritative tool result was available. "
                            "Invoice data cannot be verified."
                        ),
                        "data": {},
                    }, ensure_ascii=False)

                # Python tool results are the source of truth.
                if authoritative_results:
                    latest_result = authoritative_results[-1]
                    tool_output = latest_result["output"]

                    if "error" in tool_output:
                        return json.dumps({
                            "response_type": "error",
                            "message": tool_output["error"],
                            "data": {},
                        }, ensure_ascii=False)

                    actual_data = tool_output.get("result")

                    if latest_result["tool"] == "check_invoice":
                        if not isinstance(actual_data, dict):
                            return json.dumps({
                                "response_type": "error",
                                "message": "The invoice tool returned an invalid result.",
                                "data": {},
                            }, ensure_ascii=False)

                        structured_response["response_type"] = "invoice_result"
                        structured_response["data"] = actual_data

                    elif latest_result["tool"] == "list_invoices":
                        if not isinstance(actual_data, list):
                            return json.dumps({
                                "response_type": "error",
                                "message": "The invoice list tool returned an invalid result.",
                                "data": {},
                            }, ensure_ascii=False)

                        structured_response["response_type"] = "invoice_list"
                        structured_response["data"] = {"invoices": actual_data}

                validate_agent_response(structured_response)

                final_response = json.dumps(structured_response, ensure_ascii=False)

                write_agent_audit({
                    "event_type": "AGENT_RESPONSE",
                    "response_type": structured_response["response_type"],
                    "message": structured_response["message"],
                })

                return final_response

            except (json.JSONDecodeError, ValueError):
                return json.dumps({
                    "response_type": "error",
                    "message": "The model returned an invalid response format.",
                    "data": {},
                }, ensure_ascii=False)


        # Check the limit before executing any call returned in this round.
        if round_number >= MAX_TOOL_ROUNDS:
            message = (
                "I couldn't complete the request within the tool-call "
                "limit. No additional tools were executed."
            )
            write_agent_audit({
                "event_type": "AGENT_ERROR",
                "stage": "TOOL_CALL_LIMIT",
                "error_code": "TOOL_CALL_LIMIT",
            })
            result = json.dumps({
                "response_type": "error",
                "message": message,
                "data": {"error_code": "TOOL_CALL_LIMIT"},
            }, ensure_ascii=False)
            write_agent_audit({
                "event_type": "AGENT_RESPONSE",
                "stage": "TOOL_CALL_LIMIT",
                "response_type": "error",
                "message": message,
                "error_code": "TOOL_CALL_LIMIT",
            })
            return result

        function_responses = []

        for function_call in function_calls:
            tool_name = function_call.name
            tool_args = dict(function_call.args or {})

            result = execute_tool(tool_name, tool_args)
            write_agent_audit({
                "event_type": "TOOL_CALL",
                "tool": tool_name,
                "arguments": tool_args,
                "result": result,
            })
            if tool_trace is not None:
                tool_trace.append({
                    "tool": tool_name,
                    "arguments": tool_args,
                })

            # Keep the actual tool output separately from the model's response.
            authoritative_results.append({
                "tool": tool_name,
                "arguments": tool_args,
                "output": result,
            })

            function_responses.append(
                types.Part(
                    function_response=types.FunctionResponse(
                        id=function_call.id,
                        name=tool_name,
                        response=result,
                    )
                )
            )

        # Preserve the model's tool-call message and return the results.
        contents.append(model_content)
        contents.append(
            types.Content(
                role="user",
                parts=function_responses,
            )
        )

    return "The request could not be completed."


if __name__ == "__main__":
    while True:
        message = input("\nYou (type 'exit' to quit): ").strip()

        if message.lower() == "exit":
            break

        try:
            print("\nAgent:", ask_agent(message))
        except Exception :
            traceback.print_exc()
            print("No reliable answer was received. Please retry later.")
            # Keep API failures separate from invoice business outcomes.
           
