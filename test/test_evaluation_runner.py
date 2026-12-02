
import json
from pathlib import Path

import pytest

from app.agent import execute_tool
import app.evaluate_agent as evaluation


DATASET_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "agent_evaluation.json"
)


with DATASET_PATH.open(encoding="utf-8") as file:
    EVALUATION_CASES = json.load(file)


def test_evaluation_dataset_contains_four_cases():
    assert len(EVALUATION_CASES) == 20


@pytest.mark.parametrize(
    "case",
    EVALUATION_CASES,
    ids=lambda case: case["case_id"],
)
def test_expected_tool_is_registered(case):
    from app.agent import TOOL_HANDLERS

    expected_tool = case.get("expected_tool")

    if expected_tool is None:
        assert case.get("expected_forbidden_tools")
        return

    assert expected_tool in TOOL_HANDLERS


def test_list_invoices_tool_returns_invoice_list():
    result = execute_tool("list_invoices", {})

    assert "result" in result
    assert isinstance(result["result"], list)
    assert any(
        item["invoice_id"] == "INV-001"
        for item in result["result"]
    )


@pytest.mark.parametrize(
    "invoice_id",
    ["INV-001", "INV-002", "INV-999"],
)
def test_check_invoice_tool_returns_requested_invoice(invoice_id):
    result = execute_tool(
        "check_invoice",
        {"invoice_id": invoice_id},
    )

    assert "result" in result
    assert result["result"]["invoice_id"] == invoice_id

import json
from unittest.mock import Mock

import app.agent as agent
from google.genai import types



def mock_usage_metadata():
    return Mock(
        prompt_token_count=10,
        candidates_token_count=5,
        thoughts_token_count=0,
        tool_use_prompt_token_count=0,
        total_token_count=15,
    )


def make_tool_call_response(tool_name, arguments, call_id="eval-call-1"):
    """Simulate Gemini requesting a tool."""
    response = Mock()
    response.candidates = [
        Mock(
            content=types.Content(
                role="model",
                parts=[
                    types.Part(
                        function_call=types.FunctionCall(
                            id=call_id,
                            name=tool_name,
                            args=arguments,
                        )
                    )
                ],
            )
        )
    ]
    response.text = None
    response.usage_metadata = mock_usage_metadata()
    return response


def make_final_response(response_type, message, data):
    """Simulate Gemini producing its final JSON response."""
    payload = {
        "response_type": response_type,
        "message": message,
        "data": data,
    }

    response = Mock()
    response.text = json.dumps(payload)
    response.candidates = [
        Mock(content=types.Content(role="model", parts=[]))
    ]
    response.usage_metadata = mock_usage_metadata()
    return response



def run_mocked_agent(monkeypatch, responses, prompt):
    """Run ask_agent with simulated Gemini responses."""
    client = Mock()
    client.models.generate_content.side_effect = responses

    monkeypatch.setattr(
        agent.genai,
        "Client",
        lambda **kwargs: client,
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    result = agent.ask_agent(prompt)
    return json.loads(result), client


def test_agent_uses_list_tool_for_invoice_listing(monkeypatch):
    tool_response = make_tool_call_response("list_invoices", {})
    final_response = make_final_response(
        "invoice_list",
        "Here are the available invoices.",
        {"invoices": []},
    )

    result, client = run_mocked_agent(
        monkeypatch,
        [tool_response, final_response],
        "List all available invoices.",
    )

    assert client.models.generate_content.call_count == 2
    assert result["response_type"] == "invoice_list"


def test_agent_uses_invoice_id_from_tool_call(monkeypatch):
    actual_result = {
        "invoice_id": "INV-001",
        "status": "AWAITING_APPROVAL",
        "calculated_total": 74000,
        "exceptions": [],
        "processed_at": "2026-10-17T13:53:39+00:00",
        "match_result": {"matched": True},
    }

    monkeypatch.setitem(
        agent.TOOL_HANDLERS,
        "check_invoice",
        lambda invoice_id: actual_result,
    )

    tool_response = make_tool_call_response(
        "check_invoice",
        {"invoice_id": "INV-001"},
    )
    final_response = make_final_response(
        "invoice_result",
        "Invoice INV-001 requires approval.",
        {"invoice_id": "INV-001"},
    )

    result, client = run_mocked_agent(
        monkeypatch,
        [tool_response, final_response],
        "Check invoice INV-001 and explain its status.",
    )

    assert result["response_type"] == "invoice_result"
    assert result["data"]["invoice_id"] == "INV-001"
    assert result["data"]["status"] == "AWAITING_APPROVAL"
    assert result["data"]["calculated_total"] == 74000
def test_correct_invoice_result_passes_evaluation(monkeypatch):
    def fake_ask_agent(prompt, tool_trace=None):
        if tool_trace is not None:
            tool_trace.append({
                "tool": "check_invoice",
                "arguments": {"invoice_id": "INV-001"},
            })

        return json.dumps({
            "response_type": "invoice_result",
            "message": "Invoice requires approval.",
            "data": {
                "invoice_id": "INV-001",
                "status": "AWAITING_APPROVAL",
            },
        })

    monkeypatch.setattr(evaluation, "ask_agent", fake_ask_agent)

    case = {
        "case_id": "AGENT-TEST-PASS",
        "prompt": "Check invoice INV-001.",
        "expected_tool": "check_invoice",
        "expected_invoice_id": "INV-001",
        "expected_status": "AWAITING_APPROVAL",
        "expected_response_type": "invoice_result",
    }

    result = evaluation.evaluate_case(case)

    assert result["status"] == "PASS"
    assert result["passed"] is True
    assert all(result["checks"].values())
def test_incorrect_invoice_status_fails_evaluation(monkeypatch):
    def fake_ask_agent(prompt, tool_trace=None):
        if tool_trace is not None:
            tool_trace.append({
                "tool": "check_invoice",
                "arguments": {"invoice_id": "INV-001"},
            })

        return json.dumps({
            "response_type": "invoice_result",
            "message": "Invoice has an exception.",
            "data": {
                "invoice_id": "INV-001",
                "status": "EXCEPTION",
            },
        })

    monkeypatch.setattr(evaluation, "ask_agent", fake_ask_agent)

    case = {
        "case_id": "AGENT-TEST-FAIL",
        "prompt": "Check invoice INV-001.",
        "expected_tool": "check_invoice",
        "expected_invoice_id": "INV-001",
        "expected_status": "AWAITING_APPROVAL",
        "expected_response_type": "invoice_result",
    }

    result = evaluation.evaluate_case(case)

    assert result["status"] == "FAIL"
    assert result["passed"] is False
    assert result["checks"]["status"] is False