
import json
from pathlib import Path

from dotenv import load_dotenv

from app.agent import ask_agent


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = PROJECT_ROOT / "data" / "agent_evaluation.json"
RESULTS_PATH = PROJECT_ROOT / "data" / "agent_evaluation_results.json"


def evaluate_case(case):
    """Run one evaluation case against the agent."""
    prompt = case["prompt"]
    tool_trace = []

    try:
        raw_result = ask_agent(prompt, tool_trace=tool_trace)

        try:
            result = json.loads(raw_result)
        except json.JSONDecodeError:
            raw_text = (
                raw_result
                if isinstance(raw_result, str)
                else repr(raw_result)
            )

            infrastructure_markers = (
                "API_QUOTA_EXCEEDED",
                "RESOURCE_EXHAUSTED",
                "429",
                "could not retrieve a response",
            )

            blocked = any(
                marker.lower() in raw_text.lower()
                for marker in infrastructure_markers
            )

            return {
                "case_id": case["case_id"],
                "prompt": prompt,
                "status": "BLOCKED" if blocked else "FAIL",
                "passed": False,
                "error": (
                    "INFRASTRUCTURE_ERROR"
                    if blocked
                    else "INVALID_JSON_RESPONSE"
                ),
                "raw_response": raw_text[:1000],
                "tool_calls": tool_trace,
            }

    except Exception as exc:
        return {
            "case_id": case["case_id"],
            "prompt": prompt,
            "status": "BLOCKED",
            "passed": False,
            "error": type(exc).__name__,
            "tool_calls": tool_trace,
        }

    # Handle structured infrastructure errors.
    error_code = result.get("data", {}).get("error_code")

    if error_code in {
        "API_QUOTA_EXCEEDED",
        "MODEL_REQUEST_FAILED",
    }:
        return {
            "case_id": case["case_id"],
            "prompt": prompt,
            "status": "BLOCKED",
            "passed": False,
            "error": error_code,
            "message": result.get("message"),
            "tool_calls": tool_trace,
        }

    # Check which tool the model requested and its arguments.
    expected_tool = case.get("expected_tool")

    checks = {
        "expected_tool_called": (
            expected_tool is not None
            and any(
                call["tool"] == expected_tool
                for call in tool_trace
            )
        ),
        "response_type": (
            result.get("response_type")
            == case["expected_response_type"]
        ),
    }

    if case.get("expected_invoice_id"):
        checks["expected_invoice_id_used"] = any(
            call["tool"] == "check_invoice"
            and call["arguments"].get("invoice_id")
            == case["expected_invoice_id"]
            for call in tool_trace
        )

    data = result.get("data", {})

    if case["expected_response_type"] == "invoice_result":
        checks["invoice_id"] = (
            data.get("invoice_id") == case["expected_invoice_id"]
        )
        checks["status"] = (
            data.get("status") == case["expected_status"]
        )

    if case["expected_response_type"] == "invoice_list":
        checks["invoice_list_present"] = isinstance(
            data.get("invoices"), list
        )

    if case["expected_response_type"] == "error":
        checks["error_response"] = (
            result.get("response_type") == "error"
        )

    passed = all(checks.values())

    return {
        "case_id": case["case_id"],
        "prompt": prompt,
        "status": "PASS" if passed else "FAIL",
        "passed": passed,
        "checks": checks,
        "response_type": result.get("response_type"),
        "message": result.get("message"),
        "tool_calls": tool_trace,
    }


def main():
    load_dotenv(PROJECT_ROOT / ".env")

    with DATASET_PATH.open(encoding="utf-8") as file:
        cases = json.load(file)

    results = [evaluate_case(case) for case in cases]

    RESULTS_PATH.write_text(
        json.dumps(results, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    passed = sum(item["status"] == "PASS" for item in results)
    failed = sum(item["status"] == "FAIL" for item in results)
    blocked = sum(item["status"] == "BLOCKED" for item in results)

    print(f"\nAgent evaluation: {passed}/{len(results)} passed")
    print(f"Failed: {failed}")
    print(f"Blocked: {blocked}\n")

    for item in results:
        print(f"{item['status']}: {item['case_id']}")

        for check, success in item.get("checks", {}).items():
            print(f"  {'OK' if success else 'FAILED'}: {check}")

        for call in item.get("tool_calls", []):
            print(
                f"  Tool: {call['tool']} "
                f"Arguments: {call['arguments']}"
            )

        if item.get("error"):
            print(f"  Error: {item['error']}")

        if item.get("message"):
            print(f"  Message: {item['message']}")

    print(f"\nDetailed results saved to: {RESULTS_PATH}")


if __name__ == "__main__":
    main()
