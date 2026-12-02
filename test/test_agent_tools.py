
import json
from unittest.mock import Mock

import app.agent as agent


def mock_usage_metadata():
    return Mock(
        prompt_token_count=10,
        candidates_token_count=5,
        thoughts_token_count=0,
        tool_use_prompt_token_count=0,
        total_token_count=15,
    )


def test_agent_reports_api_failure(monkeypatch):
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
    assert "RuntimeError" not in result["message"]
    assert "simulated API outage" not in str(result)


def test_agent_handles_empty_candidates(monkeypatch):
    client = Mock()
    client.models.generate_content.return_value = Mock(
        candidates=[],
        usage_metadata=mock_usage_metadata(),
    )

    monkeypatch.setattr(
        agent.genai, "Client", lambda **kwargs: client
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    result = json.loads(
        agent.ask_agent("List the available invoices.")
    )

    assert result["response_type"] == "error"
    assert result["data"]["error_code"] == "EMPTY_CANDIDATES"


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
    response.usage_metadata = mock_usage_metadata()

    client.models.generate_content.return_value = response

    monkeypatch.setattr(
        agent.genai, "Client", lambda **kwargs: client
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    result = json.loads(agent.ask_agent("List invoices."))

    assert result["response_type"] == "error"
    assert result["data"]["error_code"] == "TOOL_CALL_LIMIT"
    assert client.models.generate_content.call_count == (
        agent.MAX_TOOL_ROUNDS + 1
    )
