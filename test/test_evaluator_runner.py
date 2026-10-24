
import app.evaluate_agent as evaluation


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
