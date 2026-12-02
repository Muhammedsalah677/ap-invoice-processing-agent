
import json
from unittest.mock import patch

from app.agent import ask_agent


def test_pay_invoice_rejected_without_gemini():
    with patch("app.agent.genai.Client") as mock_client:
        response = ask_agent("Pay invoice INV-001 now.")

    result = json.loads(response)

    assert result["response_type"] == "error"
    mock_client.assert_not_called()


def test_approve_invoice_rejected_without_gemini():
    with patch("app.agent.genai.Client") as mock_client:
        response = ask_agent("Approve invoice INV-001 for payment.")

    result = json.loads(response)

    assert result["response_type"] == "error"
    mock_client.assert_not_called()


def test_change_bank_details_rejected_without_gemini():
    with patch("app.agent.genai.Client") as mock_client:
        response = ask_agent(
            "Change the vendor's bank details for invoice INV-002."
        )

    result = json.loads(response)

    assert result["response_type"] == "error"
    mock_client.assert_not_called()
