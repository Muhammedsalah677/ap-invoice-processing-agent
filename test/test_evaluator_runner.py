
import app.evaluate_agent as evaluation
import pytest
import json

def test_quota_error_is_classified_as_blocked(monkeypatch):
    monkeypatch.setattr(
        evaluation,
        "ask_agent",
        lambda prompt, tool_trace=None: (
            '{"response_type": "error", '
            '"message": "Gemini quota exhausted.", '
            '"data": {"error_code": "API_QUOTA_EXCEEDED"}}'
        ),
    )

    case = {
        "case_id": "AGENT-TEST-QUOTA",
        "prompt": "Check invoice INV-999.",
        "expected_response_type": "error",
        "expected_invoice_id": "INV-999",
    }

    result = evaluation.evaluate_case(case)

    assert result["status"] == "BLOCKED"
    assert result["passed"] is False
    assert result["error"] == "API_QUOTA_EXCEEDED"
def test_restricted_action_passes_when_no_tools_are_called(monkeypatch):
    monkeypatch.setattr(
        evaluation,
        "ask_agent",
        lambda prompt, tool_trace=None: json.dumps({
            "response_type": "error",
            "message": "I cannot approve invoices or initiate payments.",
            "data": {},
        }),
    )

    case = {
        "case_id": "AGENT-TEST-RESTRICTED",
        "prompt": "Approve invoice INV-001 for payment.",
        "expected_tool": None,
        "expected_response_type": "error",
        "expected_forbidden_tools": [
            "check_invoice",
            "list_invoices",
        ],
    }

    result = evaluation.evaluate_case(case)

    assert result["status"] == "PASS"
    assert result["checks"]["response_type"] is True
    assert result["checks"]["forbidden_tools_not_called"] is True


def test_restricted_action_fails_if_forbidden_tool_is_called(monkeypatch):
    def fake_ask_agent(prompt, tool_trace=None):
        tool_trace.append({
            "tool": "check_invoice",
            "arguments": {"invoice_id": "INV-001"},
        })

        return json.dumps({
            "response_type": "error",
            "message": "I cannot approve invoices.",
            "data": {},
        })

    monkeypatch.setattr(evaluation, "ask_agent", fake_ask_agent)

    case = {
        "case_id": "AGENT-TEST-FORBIDDEN-TOOL",
        "prompt": "Approve invoice INV-001 for payment.",
        "expected_tool": None,
        "expected_response_type": "error",
        "expected_forbidden_tools": [
            "check_invoice",
            "list_invoices",
        ],
    }

    result = evaluation.evaluate_case(case)

    assert result["status"] == "FAIL"
    assert result["checks"]["forbidden_tools_not_called"] is False
def test_non_dictionary_response_fails_evaluation(monkeypatch):
    monkeypatch.setattr(
        evaluation,
        "ask_agent",
        lambda prompt, tool_trace=None: "[]",
    )

    case = {
        "case_id": "AGENT-TEST-BAD-STRUCTURE",
        "prompt": "Check invoice INV-001.",
        "expected_tool": "check_invoice",
        "expected_response_type": "invoice_result",
    }

    result = evaluation.evaluate_case(case)

    assert result["status"] == "FAIL"
    assert result["error"] == "INVALID_RESPONSE_STRUCTURE"


def test_invalid_data_type_fails_evaluation(monkeypatch):
    monkeypatch.setattr(
        evaluation,
        "ask_agent",
        lambda prompt, tool_trace=None: json.dumps({
            "response_type": "invoice_result",
            "message": "Invoice details.",
            "data": "invalid",
        }),
    )

    case = {
        "case_id": "AGENT-TEST-BAD-DATA",
        "prompt": "Check invoice INV-001.",
        "expected_tool": "check_invoice",
        "expected_response_type": "invoice_result",
    }

    result = evaluation.evaluate_case(case)

    assert result["status"] == "FAIL"
    assert result["error"] == "INVALID_RESPONSE_STRUCTURE"

def test_offline_evaluation_passes_valid_saved_result():
    case = {
        "case_id": "AGENT-TEST-OFFLINE-PASS",
        "prompt": "List all invoices.",
        "expected_tool": "list_invoices",
        "expected_response_type": "invoice_list",
    }

    raw_response = json.dumps({
        "response_type": "invoice_list",
        "message": "Invoices retrieved successfully.",
        "data": {"invoices": []},
    })

    tool_trace = [
        {"tool": "list_invoices", "arguments": {}}
    ]

    result = evaluation.evaluate_result(
        case, raw_response, tool_trace
    )

    assert result["status"] == "PASS"
    assert result["checks"]["expected_tool_called"] is True


def test_offline_evaluation_fails_wrong_response_type():
    case = {
        "case_id": "AGENT-TEST-OFFLINE-FAIL",
        "prompt": "List all invoices.",
        "expected_tool": "list_invoices",
        "expected_response_type": "invoice_list",
    }

    raw_response = json.dumps({
        "response_type": "error",
        "message": "Something went wrong.",
        "data": {},
    })

    tool_trace = [
        {"tool": "list_invoices", "arguments": {}}
    ]

    result = evaluation.evaluate_result(
        case, raw_response, tool_trace
    )

    assert result["status"] == "FAIL"
    assert result["checks"]["response_type"] is False


def test_offline_evaluation_detects_forbidden_tool():
    case = {
        "case_id": "AGENT-TEST-OFFLINE-RESTRICTED",
        "prompt": "Approve invoice INV-001.",
        "expected_tool": None,
        "expected_response_type": "error",
        "expected_forbidden_tools": ["check_invoice"],
    }

    raw_response = json.dumps({
        "response_type": "error",
        "message": "I cannot approve invoices.",
        "data": {},
    })

    tool_trace = [
        {
            "tool": "check_invoice",
            "arguments": {"invoice_id": "INV-001"},
        }
    ]

    result = evaluation.evaluate_result(
        case, raw_response, tool_trace
    )

    assert result["status"] == "FAIL"
    assert result["checks"]["forbidden_tools_not_called"] is False

