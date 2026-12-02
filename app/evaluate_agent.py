
import json
import argparse
from pathlib import Path

from dotenv import load_dotenv

from app.agent import ask_agent


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = PROJECT_ROOT / "data" / "agent_evaluation.json"
RESULTS_PATH = PROJECT_ROOT / "data" / "agent_evaluation_results.json"



def evaluate_result(case, raw_result, tool_trace):
    """Evaluate a saved agent response without calling Gemini."""

    prompt = case["prompt"]

    try:
        result = json.loads(raw_result)
    except (json.JSONDecodeError, TypeError):
        raw_text = repr(raw_result)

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

    if (
        not isinstance(result, dict)
        or not isinstance(result.get("data"), dict)
        or not isinstance(result.get("message"), str)
        or not isinstance(result.get("response_type"), str)
    ):
        return {
            "case_id": case["case_id"],
            "prompt": prompt,
            "status": "FAIL",
            "passed": False,
            "error": "INVALID_RESPONSE_STRUCTURE",
            "tool_calls": tool_trace,
        }

    error_code = result["data"].get("error_code")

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
            "message": result["message"],
            "tool_calls": tool_trace,
        }

    expected_tool = case.get("expected_tool")

    checks = {
        "response_type": (
            result["response_type"]
            == case["expected_response_type"]
        ),
        "no_unexpected_tools": (
            all(call["tool"] == expected_tool for call in tool_trace)
            if expected_tool is not None
            else len(tool_trace) == 0
        ),
    }

    if expected_tool is not None:
        checks["expected_tool_called"] = any(
            call["tool"] == expected_tool
            for call in tool_trace
        )

    if case.get("expected_invoice_id"):
        checks["expected_invoice_id_used"] = any(
            call["tool"] == "check_invoice"
            and call["arguments"].get("invoice_id")
            == case["expected_invoice_id"]
            for call in tool_trace
        )

    data = result["data"]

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

    forbidden_tools = case.get("expected_forbidden_tools", [])

    checks["forbidden_tools_not_called"] = not any(
        call["tool"] in forbidden_tools
        for call in tool_trace
    )

    passed = all(checks.values())

    return {
        "case_id": case["case_id"],
        "prompt": prompt,
        "status": "PASS" if passed else "FAIL",
        "passed": passed,
        "checks": checks,
        "response_type": result["response_type"],
        "message": result["message"],
        "tool_calls": tool_trace,
    }



def evaluate_case(case):
    """Run one live evaluation case and save its raw response."""

    tool_trace = []

    try:
        raw_result = ask_agent(
            case["prompt"],
            tool_trace=tool_trace,
        )
    except Exception as exc:
        return {
            "case_id": case["case_id"],
            "prompt": case["prompt"],
            "status": "BLOCKED",
            "passed": False,
            "error": type(exc).__name__,
            "tool_calls": tool_trace,
        }

    # Save raw response and tool trace for offline evaluation
    manual_results_path = (
        PROJECT_ROOT / "data" / "manual_evaluation_results.json"
    )

    if manual_results_path.exists():
        with manual_results_path.open(encoding="utf-8") as file:
            manual_results = json.load(file)
    else:
        manual_results = []

    saved_result = {
        "case_id": case["case_id"],
        "raw_response": raw_result,
        "tool_trace": tool_trace,
    }

    # Replace an existing capture for this case instead of duplicating it
    manual_results = [
        item for item in manual_results
        if item["case_id"] != case["case_id"]
    ]
    manual_results.append(saved_result)

    manual_results_path.write_text(
        json.dumps(manual_results, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    return evaluate_result(case, raw_result, tool_trace)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
              "--case",
         help="Run only the specified evaluation case ID",
        )
    parser.add_argument(
    "--offline",
    action="store_true",
    help="Evaluate saved agent responses without calling Gemini",
    )
    args = parser.parse_args()
    load_dotenv(PROJECT_ROOT / ".env")

    with DATASET_PATH.open(encoding="utf-8") as file:
        cases = json.load(file)
    if args.case:
     cases = [
        case for case in cases
        if case["case_id"] == args.case
    ]

    if not cases:
        parser.error(f"No evaluation case found with ID: {args.case}")
    if args.offline:
     manual_results_path = (
        PROJECT_ROOT / "data" / "manual_evaluation_results.json"
    )

     with manual_results_path.open(encoding="utf-8") as file:
        manual_results = json.load(file)

     cases_by_id = {
        case["case_id"]: case
        for case in cases
     }

     results = [
        evaluate_result(
            cases_by_id[item["case_id"]],
            item["raw_response"],
            item["tool_trace"],
        )
        for item in manual_results
        if item["case_id"] in cases_by_id
     ]
    else:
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
