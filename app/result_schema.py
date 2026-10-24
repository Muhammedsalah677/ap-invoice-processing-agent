
from datetime import datetime

ALLOWED_STATUSES = {
    "READY",
    "AWAITING_APPROVAL",
    "EXCEPTION",
    "NOT_FOUND",
    "PROCESSING_ERROR",
}

REQUIRED_FIELDS = {
    "invoice_id",
    "status",
    "exceptions",
    "processed_at",
}


def validate_result(result):
    """Validate the structure and basic types of a workflow result."""

    if not isinstance(result, dict):
        raise ValueError("Result must be a dictionary")

    missing = REQUIRED_FIELDS - result.keys()
    if missing:
        raise ValueError(
            f"Missing required fields: {sorted(missing)}"
        )

    if not isinstance(result["invoice_id"], str) or not result["invoice_id"]:
        raise ValueError("invoice_id must be a non-empty string")

    if result["status"] not in ALLOWED_STATUSES:
        raise ValueError(f"Invalid status: {result['status']}")

    if not isinstance(result["exceptions"], list):
        raise ValueError("exceptions must be a list")

    if not all(isinstance(item, str) for item in result["exceptions"]):
        raise ValueError("Every exception must be a string")

    if not isinstance(result["processed_at"], str):
        raise ValueError("processed_at must be a string")

    try:
        datetime.fromisoformat(
            result["processed_at"].replace("Z", "+00:00")
        )
    except ValueError as exc:
        raise ValueError("processed_at must be a valid ISO timestamp") from exc

    if "calculated_total" in result:
        total = result["calculated_total"]

        if (
            isinstance(total, bool)
            or not isinstance(total, (int, float))
            or total < 0
        ):
            raise ValueError(
                "calculated_total must be a non-negative number"
            )

    if "match_result" in result and not isinstance(
        result["match_result"], dict
    ):
        raise ValueError("match_result must be a dictionary")

    return True
