
import pytest

from app.agent_response_schema import validate_agent_response


def test_valid_invoice_response():
    response = {
        "response_type": "invoice_result",
        "message": "Invoice requires approval.",
        "data": {
            "invoice_id": "INV-001",
            "status": "AWAITING_APPROVAL",
        },
    }

    assert validate_agent_response(response) is True


def test_valid_error_response():
    response = {
        "response_type": "error",
        "message": "Invoice could not be retrieved.",
        "data": {},
    }

    assert validate_agent_response(response) is True


def test_rejects_missing_fields():
    response = {
        "response_type": "error",
        "message": "Request failed.",
    }

    with pytest.raises(ValueError):
        validate_agent_response(response)


def test_rejects_invalid_response_type():
    response = {
        "response_type": "unknown",
        "message": "Test",
        "data": {},
    }

    with pytest.raises(ValueError):
        validate_agent_response(response)


def test_rejects_non_dictionary_data():
    response = {
        "response_type": "invoice_result",
        "message": "Invoice result",
        "data": [],
    }

    with pytest.raises(ValueError):
        validate_agent_response(response)


def test_error_response_must_have_empty_data():
    response = {
        "response_type": "error",
        "message": "Request failed.",
        "data": {"status": "READY"},
    }

    with pytest.raises(ValueError):
        validate_agent_response(response)
