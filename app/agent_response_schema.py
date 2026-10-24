
ALLOWED_RESPONSE_TYPES = {
    "invoice_result",
    "invoice_list",
    "error",
}

REQUIRED_FIELDS = {
    "response_type",
    "message",
    "data",
}


def validate_agent_response(response):
    """Validate the structure of an agent response."""

    if not isinstance(response, dict):
        raise ValueError("Response must be a dictionary")

    if set(response) != REQUIRED_FIELDS:
        raise ValueError(
            "Response must contain exactly: "
            + ", ".join(sorted(REQUIRED_FIELDS))
        )

    if response["response_type"] not in ALLOWED_RESPONSE_TYPES:
        raise ValueError("Invalid response_type")

    if not isinstance(response["message"], str):
        raise ValueError("message must be a string")

    if not isinstance(response["data"], dict):
        raise ValueError("data must be a dictionary")

    if response["response_type"] == "error" and response["data"]:
        raise ValueError("Error responses must have empty data")

    return True
