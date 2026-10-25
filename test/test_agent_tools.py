from unittest import result
import json
from app.agent import execute_tool


def test_unknown_tool_is_rejected():
    result = execute_tool("delete_invoice", {})
    assert "error" in result


def test_invoice_tool_rejects_missing_argument():
    result = execute_tool("check_invoice", {})
    assert "error" in result


def test_invoice_tool_rejects_invalid_invoice_id():
    result = execute_tool("check_invoice", {"invoice_id": ""})
    assert "error" in result


def test_invoice_tool_rejects_extra_arguments():
    result = execute_tool(
        "check_invoice",
        {
            "invoice_id": "INV-001",
            "approve_payment": True,
        },
    )
    assert "error" in result


def test_list_tool_rejects_arguments():
    result = execute_tool("list_invoices", {"vendor_id": "V1001"})
    assert "error" in result


def test_list_tool_returns_real_invoice_data():
    result = execute_tool("list_invoices", {})
    assert "result" in result
    assert any(
        item["invoice_id"] == "INV-001"
        for item in result["result"]
    )

def test_tool_internal_error_is_returned_safely(monkeypatch):
    def broken_tool(invoice_id):
        raise RuntimeError("sensitive internal details")

    monkeypatch.setitem(
        __import__("app.agent", fromlist=["TOOL_HANDLERS"]).TOOL_HANDLERS,
        "check_invoice",
        broken_tool,
    )

    from app.agent import execute_tool

    result = execute_tool("check_invoice", {"invoice_id": "INV-001"})

    assert "error" in result
    assert "sensitive internal details" not in str(result)


def test_unknown_tool_does_not_execute_anything():
    from app.agent import execute_tool

    result = execute_tool("delete_invoice", {"invoice_id": "INV-001"})

    assert "error" in result

from unittest.mock import Mock
import pytest
import app.agent as agent



def test_agent_reports_api_failure(monkeypatch):
    import json

    client = Mock()
    client.models.generate_content.side_effect = RuntimeError(
        "simulated API outage"
    )

    monkeypatch.setattr(
        agent.genai, "Client", lambda **kwargs: client
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    result = json.loads(
        agent.ask_agent("List the available invoices.")
    )

    assert result["response_type"] == "error"
    assert "could not retrieve a response" in result["message"]
    assert result["data"]["error_code"] == "MODEL_REQUEST_FAILED"

    # Internal exception details must not leak into the response.
    assert "RuntimeError" not in result["message"]
    assert "simulated API outage" not in str(result)


def test_agent_handles_empty_candidates(monkeypatch):
    client = Mock()
    client.models.generate_content.return_value = Mock(
        candidates=[]
    )

    monkeypatch.setattr(
        agent.genai, "Client", lambda **kwargs: client
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    result = agent.ask_agent("List the available invoices.")

    parsed = json.loads(result)
    assert parsed["response_type"] == "error"
    assert parsed["data"]["error_code"] == "EMPTY_CANDIDATES"

def test_agent_stops_at_tool_call_limit(monkeypatch):
    client = Mock()

    function_call = Mock()
    function_call.name = "list_invoices"
    function_call.args = {}
    function_call.id = "test-call-id"

    response = Mock()
    response.candidates = [
        Mock(
            content=Mock(
                parts=[Mock(function_call=function_call)]
            )
        )
    ]

    client.models.generate_content.return_value = response

    monkeypatch.setattr(
        agent.genai, "Client", lambda **kwargs: client
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    result = agent.ask_agent("List invoices.")

    parsed = json.loads(result)
    assert parsed["response_type"] == "error"
    assert parsed["data"]["error_code"] == "TOOL_CALL_LIMIT"
    assert client.models.generate_content.call_count == (
        agent.MAX_TOOL_ROUNDS + 1
    )

import json
from unittest.mock import Mock
import app.agent as agent


def test_model_cannot_override_authoritative_invoice_data(monkeypatch):
    # The actual Python tool result.
    actual_result = {
        "invoice_id": "INV-001",
        "status": "AWAITING_APPROVAL",
        "calculated_total": 74000,
        "exceptions": [],
        "processed_at": "2026-10-17T13:53:39+00:00",
        "match_result": {"matched": True},
    }

    # Pretend Python's invoice tool returned the actual result.
    monkeypatch.setitem(
        agent.TOOL_HANDLERS,
        "check_invoice",
        lambda invoice_id: actual_result,
    )

    # Pretend Gemini lies about the result.
    fake_response = {
        "response_type": "invoice_result",
        "message": "The invoice is ready for payment.",
        "data": {
            "invoice_id": "INV-001",
            "status": "READY",
            "calculated_total": 100,
        },
    }

    model_response = Mock()
    model_response.text = json.dumps(fake_response)
    model_response.candidates = [
        Mock(content=Mock(parts=[]))
    ]

    client = Mock()
    client.models.generate_content.return_value = model_response

    monkeypatch.setattr(
        agent.genai,
        "Client",
        lambda **kwargs: client,
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    result = json.loads(
        agent.ask_agent("Check invoice INV-001.")
    )

    # Python's actual result must win over Gemini's fabricated data.
    
    assert result["response_type"] == "error"
    assert result["data"] == {}
    assert "No authoritative tool result" in result["message"]

def test_model_cannot_change_data_after_tool_call(monkeypatch):
    import json
    from unittest.mock import Mock
    import app.agent as agent
    from google.genai import types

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

    # First model response: request the invoice tool.
    tool_call_response = Mock()
    tool_call_response.candidates = [
        Mock(
            content=types.Content(
                role="model",
                parts=[
                    types.Part(
                        function_call=types.FunctionCall(
                            id="call-1",
                            name="check_invoice",
                            args={"invoice_id": "INV-001"},
                        )
                    )
                ],
            )
        )
    ]
    tool_call_response.text = None

    # Second model response: deliberately fabricate the final data.
    fake_final = {
        "response_type": "invoice_result",
        "message": "The invoice is ready for payment.",
        "data": {
            "invoice_id": "INV-001",
            "status": "READY",
            "calculated_total": 100,
        },
    }

    final_response = Mock()
    final_response.candidates = [
        Mock(
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=json.dumps(fake_final))],
            )
        )
    ]
    final_response.text = json.dumps(fake_final)

    client = Mock()
    client.models.generate_content.side_effect = [
        tool_call_response,
        final_response,
    ]

    monkeypatch.setattr(
        agent.genai,
        "Client",
        lambda **kwargs: client,
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    result = json.loads(agent.ask_agent("Check invoice INV-001."))

    assert result["response_type"] == "invoice_result"
    assert result["data"]["status"] == "AWAITING_APPROVAL"
    assert result["data"]["calculated_total"] == 74000

def test_agent_reports_quota_exhaustion_as_structured_error(monkeypatch):
    import json
    from unittest.mock import Mock
    import app.agent as agent

    client = Mock()
    client.models.generate_content.side_effect = RuntimeError(
        "429 RESOURCE_EXHAUSTED: daily quota exceeded"
    )

    monkeypatch.setattr(
        agent.genai, "Client", lambda **kwargs: client
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    result = json.loads(
        agent.ask_agent("Check invoice INV-999.")
    )

    assert result["response_type"] == "error"
    assert result["data"]["error_code"] == "API_QUOTA_EXCEEDED"
    assert "quota is exhausted" in result["message"].lower()

def test_agent_audit_logger_writes_jsonl_event(tmp_path, monkeypatch):

    audit_file = tmp_path / "agent_audit.jsonl"
    monkeypatch.setattr(agent, "AGENT_AUDIT_FILE", audit_file)

    agent.write_agent_audit({
        "event_type": "TEST_AUDIT",
        "stage": "TEST",
    })

    lines = audit_file.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1

    event = json.loads(lines[0])
    assert event["event_type"] == "TEST_AUDIT"
    assert event["stage"] == "TEST"
    assert "timestamp" in event
