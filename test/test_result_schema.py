
import pytest

from app.result_schema import validate_result


def valid_result():
    return {
        "invoice_id": "INV-001",
        "status": "AWAITING_APPROVAL",
        "exceptions": [],
        "processed_at": "2026-10-16T12:00:00+00:00",
        "calculated_total": 74000,
        "match_result": {"matched": True},
    }


def test_valid_result_passes():
    assert validate_result(valid_result()) is True


def test_missing_required_field_fails():
    result = valid_result()
    del result["status"]

    with pytest.raises(ValueError, match="Missing required fields"):
        validate_result(result)


def test_unknown_status_fails():
    result = valid_result()
    result["status"] = "APPROVED_AND_PAID"

    with pytest.raises(ValueError, match="Invalid status"):
        validate_result(result)


def test_invalid_exceptions_type_fails():
    result = valid_result()
    result["exceptions"] = "No exceptions"

    with pytest.raises(ValueError, match="exceptions must be a list"):
        validate_result(result)


def test_negative_total_fails():
    result = valid_result()
    result["calculated_total"] = -100

    with pytest.raises(ValueError, match="non-negative number"):
        validate_result(result)


def test_boolean_total_fails():
    result = valid_result()
    result["calculated_total"] = True

    with pytest.raises(ValueError, match="non-negative number"):
        validate_result(result)


def test_invalid_timestamp_fails():
    result = valid_result()
    result["processed_at"] = "not-a-timestamp"

    with pytest.raises(ValueError, match="valid ISO timestamp"):
        validate_result(result)


def test_non_dictionary_result_fails():
    with pytest.raises(ValueError, match="must be a dictionary"):
        validate_result("INV-001")
