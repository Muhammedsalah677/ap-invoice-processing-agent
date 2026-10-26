
from app.data_loader import load_company_data
from app.matching import match_invoice
import math
from numbers import Real
import re

def validate_invoice_lines(invoice):
    """Return True only when every invoice line has valid fields."""

    lines = invoice.get("lines")

    if not isinstance(lines, list) or not lines:
        return False

    for line in lines:
        if not isinstance(line, dict):
            return False

        sku = line.get("sku")
        qty = line.get("qty")
        unit_price = line.get("unit_price")

        if not isinstance(sku, str) or not sku.strip():
            return False

        # bool is a subclass of int in Python, so reject it explicitly.
        if (
            isinstance(qty, bool)
            or not isinstance(qty, Real)
            or not math.isfinite(qty)
            or qty <= 0
        ):
            return False

        if (
            isinstance(unit_price, bool)
            or not isinstance(unit_price, Real)
            or not math.isfinite(unit_price)
            or unit_price < 0
        ):
            return False

    return True

def validate_additional_amounts(invoice):
    """Validate tax and shipping amounts before total calculation."""

    for field in ("tax_amount", "shipping_amount"):
        amount = invoice.get(field, 0)

        if (
            isinstance(amount, bool)
            or not isinstance(amount, Real)
            or not math.isfinite(amount)
            or amount < 0
        ):
            return False

    return True



def normalize_invoice_number(value):
    """Normalize invoice-number formatting for comparison."""
    if not isinstance(value, str) or not value.strip():
        return ""

    normalized = re.sub(r"[^A-Z0-9]", "", value.upper())

    # Treat INV-0042 and 42 as equivalent.
    if normalized.startswith("INV"):
        normalized = normalized[3:]

    # Normalize leading zeros only when the remaining value is numeric.
    if normalized.isdigit():
        normalized = normalized.lstrip("0") or "0"

    return normalized

def evaluate_invoice(invoice, data):
    """Evaluate an invoice against AP business controls."""

    exceptions = []
    findings = []
    
    # Validate invoice lines before matching or calculating totals.
    if not validate_invoice_lines(invoice):
        return {
            "invoice_id": invoice.get("invoice_id", "UNKNOWN"),
            "status": "EXCEPTION",
            "calculated_total": 0,
            "exceptions": ["INVALID_INVOICE_LINE"],
            "match_result": {
                "matched": False,
                "errors": ["INVALID_INVOICE_LINE"],
                "lines": [],
            },
        }
    
    # Validate tax and shipping before calculating the invoice total.
    if not validate_additional_amounts(invoice):
        return {
            "invoice_id": invoice.get("invoice_id", "UNKNOWN"),
            "status": "EXCEPTION",
            "calculated_total": 0,
            "exceptions": ["INVALID_INVOICE_AMOUNT"],
            "match_result": {
                "matched": False,
                "errors": ["INVALID_INVOICE_AMOUNT"],
                "lines": [],
            },
        }

    # Verify invoice currency against both the policy and purchase order.
    policy_currency = data["approval_policies"].get("currency")

    po = next(
        (
            item for item in data["purchase_orders"]
            if item["po_id"] == invoice.get("po_id")
        ),
        None,
    )

    currency_errors = []

    if po is not None and invoice.get("currency") != po.get("currency"):
        currency_errors.append("CURRENCY_MISMATCH")

    if (
        not isinstance(policy_currency, str)
        or not policy_currency.strip()
        or invoice.get("currency") != policy_currency
    ):
        currency_errors.append("POLICY_CURRENCY_MISMATCH")

    if currency_errors:
        currency_errors = sorted(set(currency_errors))
        return {
            "invoice_id": invoice.get("invoice_id", "UNKNOWN"),
            "status": "EXCEPTION",
            "calculated_total": 0,
            "exceptions": currency_errors,
            "match_result": {
                "matched": False,
                "errors": currency_errors,
                "lines": [],
            },
        }



    # 1. Vendor validation
    vendor = next(
        (
            item for item in data["vendors"]
            if item["vendor_id"] == invoice["vendor_id"]
        ),
        None,
    )

    if vendor is None:
        exceptions.append("VENDOR_NOT_FOUND")
    elif not vendor["active"]:
        exceptions.append("VENDOR_INACTIVE")
    elif vendor["blocked"]:
        exceptions.append("VENDOR_BLOCKED")

    # 2. Purchase order and three-way matching
    match = match_invoice(
        invoice,
        data["purchase_orders"],
        data["goods_receipts"],
        data["approval_policies"]["price_variance_tolerance_percent"],
    )

    exceptions.extend(match["errors"])

    # 3. Invoice date validation
    from datetime import date

    try:
        invoice_date = date.fromisoformat(invoice["invoice_date"])
        due_date = date.fromisoformat(invoice["due_date"])

        if due_date < invoice_date:
            exceptions.append("DUE_DATE_BEFORE_INVOICE_DATE")
    except (ValueError, TypeError):
        exceptions.append("INVALID_INVOICE_DATES")

    # 4. Recalculate invoice total
    calculated_subtotal = sum(
        line["qty"] * line["unit_price"]
        for line in invoice["lines"]
    )

    calculated_total = (
        calculated_subtotal
        + invoice.get("tax_amount", 0)
        + invoice.get("shipping_amount", 0)
    )

    declared_total = invoice.get("total")

    if declared_total is not None and abs(
        calculated_total - declared_total
    ) > 0.01:
        exceptions.append("INVOICE_TOTAL_MISMATCH")

    # 5. Additional charge review
    if invoice.get("shipping_amount", 0) > 0:
        exceptions.append("SHIPPING_CHARGE_REQUIRES_REVIEW")

    # 6.Duplicate detection
    current_number = normalize_invoice_number(
        invoice.get("invoice_number", "")
    )

    current_vendor = invoice.get("vendor_id")
    current_date = invoice.get("invoice_date")

    for other in data["invoices"]:
        # Do not compare the invoice against itself.
        if other.get("invoice_id") == invoice.get("invoice_id"):
            continue

        if other.get("vendor_id") != current_vendor:
            continue

        other_number = normalize_invoice_number(
            other.get("invoice_number", "")
        )

        # Compare calculated amounts, not untrusted declared totals.
        other_lines = other.get("lines", [])
        other_amount = sum(
            line["qty"] * line["unit_price"]
            for line in other_lines
        ) + other.get("tax_amount", 0) + other.get("shipping_amount", 0)

        same_number = (
            bool(current_number)
            and bool(other_number)
            and current_number == other_number
        )

        same_amount_and_date = (
            other.get("invoice_date") == current_date
            and abs(other_amount - calculated_total) <= 0.01
        )

        if same_number or same_amount_and_date:
            exceptions.append("POSSIBLE_DUPLICATE_INVOICE")
            findings.append({
                "type": "POSSIBLE_DUPLICATE_INVOICE",
                "matched_invoice_id": other.get("invoice_id"),
                "match_reason": (
                    "NORMALIZED_INVOICE_NUMBER"
                    if same_number
                    else "VENDOR_AMOUNT_DATE"
                ),
            })
            break


    # Remove duplicate exception codes
    exceptions = sorted(set(exceptions))

    if exceptions:
        status = "EXCEPTION"
    else:
        limit = data["approval_policies"]["auto_approval_limit_inr"]

        if calculated_total > limit:
            status = "AWAITING_APPROVAL"
        else:
            status = "READY"

    return {
        "invoice_id": invoice["invoice_id"],
        "status": status,
        "calculated_total": round(calculated_total, 2),
        "exceptions": exceptions,
        "match_result": match,
    }


def main():
    data = load_company_data()

    print("AP INVOICE DECISION REPORT")
    print("=" * 35)

    for invoice in data["invoices"]:
        result = evaluate_invoice(invoice, data)

        print(f"\nInvoice: {result['invoice_id']}")
        print(f"Amount: INR {result['calculated_total']:.2f}")
        print(f"Status: {result['status']}")

        for exception in result["exceptions"]:
            print(f"  [EXCEPTION] {exception}")


if __name__ == "__main__":
    main()
