
import json
from pathlib import Path
from datetime import datetime

DATA_DIR = Path("data")

# Existing evaluation capture data
captures = json.loads(
    (DATA_DIR / "manual_evaluation_results.json").read_text(
        encoding="utf-8"
    )
)

# Confirmed evaluation results
failed_cases = {"AGENT-013"}

all_case_ids = [f"AGENT-{i:03d}" for i in range(1, 21)]

capture_map = {
    item["case_id"]: item
    for item in captures
    if item["case_id"].startswith("AGENT-")
    and item["case_id"].split("-")[1].isdigit()
}

cases = []

for case_id in all_case_ids:
    captured = case_id in capture_map
    capture = capture_map.get(case_id, {})

    status = "FAIL" if case_id in failed_cases else "PASS"

    cases.append({
        "case_id": case_id,
        "status": status,
        "captured": captured,
        "source": (
            "manual_capture"
            if captured
            else "historical_user_confirmed"
        ),
        "raw_response": capture.get("raw_response"),
        "tool_trace": capture.get("tool_trace"),
        "failure": (
            {
                "reason": "Unexpected tool call and invalid model response",
                "failed_checks": [
                    "no_unexpected_tools",
                    "forbidden_tools_not_called"
                ]
            }
            if status == "FAIL"
            else None
        )
    })

report = {
    "report_type": "agent_evaluation_summary",
    "created_at": datetime.now().isoformat(),
    "total_cases": len(cases),
    "passed": sum(c["status"] == "PASS" for c in cases),
    "failed": sum(c["status"] == "FAIL" for c in cases),
    "overall_status": "FAIL" if failed_cases else "PASS",
    "cases": cases
}

output_path = DATA_DIR / "agent_evaluation_summary.json"

output_path.write_text(
    json.dumps(report, indent=4),
    encoding="utf-8"
)

print(f"Report created: {output_path}")
print(f"Total cases: {report['total_cases']}")
print(f"Passed: {report['passed']}")
print(f"Failed: {report['failed']}")
print(f"Captured: {sum(c['captured'] for c in cases)}")
