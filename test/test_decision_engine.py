
from app.data_loader import load_company_data
from app.decision_engine import evaluate_invoice


def get_invoice(data, invoice_id):
    return next(
        invoice for invoice in data["invoices"]
        if invoice["invoice_id"] == invoice_id
    )


def test_clean_match_above_approval_limit():
    data = load_company_data()
    invoice = get_invoice(data, "INV-001")

    result = evaluate_invoice(invoice, data)

    assert result["match_result"]["matched"] is True
    assert result["status"] == "AWAITING_APPROVAL"


def test_price_variance_is_blocked():
    data = load_company_data()
    invoice = get_invoice(data, "INV-002")

    result = evaluate_invoice(invoice, data)

    assert result["status"] == "EXCEPTION"
    assert any(
        error.startswith("PRICE_VARIANCE")
        for error in result["exceptions"]
    )


def test_quantity_mismatch_is_blocked():
    data = load_company_data()
    invoice = get_invoice(data, "INV-003")

    result = evaluate_invoice(invoice, data)

    assert result["status"] == "EXCEPTION"
    assert any(
        error.startswith("QUANTITY_EXCEEDS_RECEIPT")
        for error in result["exceptions"]
    )


def test_blocked_vendor_is_blocked():
    data = load_company_data()
    invoice = get_invoice(data, "INV-004")

    result = evaluate_invoice(invoice, data)

    assert result["status"] == "EXCEPTION"
    assert "VENDOR_BLOCKED" in result["exceptions"]


def test_missing_receipt_is_blocked():
    data = load_company_data()
    invoice = get_invoice(data, "INV-005")

    result = evaluate_invoice(invoice, data)

    assert result["status"] == "EXCEPTION"
    assert "GOODS_RECEIPT_MISSING" in result["exceptions"]


def test_shipping_charge_requires_review():
    data = load_company_data()
    invoice = get_invoice(data, "INV-006")

    result = evaluate_invoice(invoice, data)

    assert result["status"] == "EXCEPTION"
    assert (
        "SHIPPING_CHARGE_REQUIRES_REVIEW"
        in result["exceptions"]
    )
from copy import deepcopy

import pytest

from app.data_loader import load_company_data
from app.decision_engine import evaluate_invoice

def get_test_invoice():
    data = load_company_data()
    invoice = deepcopy(data["invoices"][0])
    return data, invoice


@pytest.mark.parametrize(
    "change_line",
    [
        lambda line: line.pop("qty"),
        lambda line: line.update({"qty": "ten"}),
        lambda line: line.update({"unit_price": "invalid"}),
        lambda line: line.update({"qty": -1}),
        lambda line: line.update({"unit_price": -10}),
    ],
)
def test_invalid_invoice_line_is_rejected(change_line):
    data, invoice = get_test_invoice()
    change_line(invoice["lines"][0])

    result = evaluate_invoice(invoice, data)

    assert result["status"] == "EXCEPTION"
    assert "INVALID_INVOICE_LINE" in result["exceptions"]


def test_currency_mismatch_is_rejected():
    data, invoice = get_test_invoice()
    invoice["currency"] = "USD"

    result = evaluate_invoice(invoice, data)

    assert result["status"] == "EXCEPTION"
    assert "CURRENCY_MISMATCH" in result["exceptions"]

@pytest.mark.parametrize(
    "field,value",
    [
        ("tax_amount", -1),
        ("tax_amount", "invalid"),
        ("tax_amount", float("nan")),
        ("shipping_amount", -1),
        ("shipping_amount", "invalid"),
        ("shipping_amount", float("inf")),
    ],
)
def test_invalid_additional_amount_is_rejected(field, value):
    data, invoice = get_test_invoice()
    invoice[field] = value

    result = evaluate_invoice(invoice, data)

    assert result["status"] == "EXCEPTION"
    assert "INVALID_INVOICE_AMOUNT" in result["exceptions"]


def test_invoice_currency_must_match_policy_currency():
    data, invoice = get_test_invoice()
    data["approval_policies"]["currency"] = "USD"

    result = evaluate_invoice(invoice, data)

    assert result["status"] == "EXCEPTION"
    assert "POLICY_CURRENCY_MISMATCH" in result["exceptions"]
