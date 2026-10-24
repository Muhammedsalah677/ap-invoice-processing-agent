
from app.data_loader import load_company_data


def validate_company_data(data):
    """Check references and basic business-rule violations."""

    vendors = {
        vendor["vendor_id"]: vendor
        for vendor in data["vendors"]
    }

    purchase_orders = {
        po["po_id"]: po
        for po in data["purchase_orders"]
    }

    receipts = data["goods_receipts"]
    invoices = data["invoices"]

    errors = []
    warnings = []

    # 1. Check purchase orders
    for po in purchase_orders.values():
        if po["vendor_id"] not in vendors:
            errors.append(
                f"{po['po_id']}: vendor does not exist"
            )

    # 2. Check goods receipts
    for receipt in receipts:
        if receipt["po_id"] not in purchase_orders:
            errors.append(
                f"{receipt['grn_id']}: purchase order does not exist"
            )

    # 3. Check invoices
    for invoice in invoices:
        invoice_id = invoice["invoice_id"]
        vendor = vendors.get(invoice["vendor_id"])
        po = purchase_orders.get(invoice["po_id"])

        if vendor is None:
            errors.append(
                f"{invoice_id}: vendor does not exist"
            )
            continue

        if vendor["blocked"]:
            warnings.append(
                f"{invoice_id}: vendor is blocked"
            )

        if po is None:
            errors.append(
                f"{invoice_id}: purchase order does not exist"
            )
            continue

        if po["vendor_id"] != invoice["vendor_id"]:
            errors.append(
                f"{invoice_id}: vendor does not match purchase order"
            )

        if po["currency"] != invoice["currency"]:
            errors.append(
                f"{invoice_id}: currency does not match purchase order"
            )

        # Index the PO and receipt lines by SKU.
        po_lines = {
            line["sku"]: line
            for line in po["lines"]
        }

        matching_receipts = [
            receipt
            for receipt in receipts
            if receipt["po_id"] == po["po_id"]
            and receipt["status"] == "RECEIVED"
        ]

        received_by_sku = {}

        for receipt in matching_receipts:
            for line in receipt["lines"]:
                sku = line["sku"]
                received_by_sku[sku] = (
                    received_by_sku.get(sku, 0)
                    + line["qty_received"]
                )

        for line in invoice["lines"]:
            sku = line["sku"]

            if sku not in po_lines:
                errors.append(
                    f"{invoice_id}: SKU {sku} is not on the PO"
                )
                continue

            if line["qty"] > po_lines[sku]["qty"]:
                warnings.append(
                    f"{invoice_id}: billed quantity exceeds "
                    f"ordered quantity for {sku}"
                )

            if sku not in received_by_sku:
                warnings.append(
                    f"{invoice_id}: no goods receipt for {sku}"
                )
            elif line["qty"] > received_by_sku[sku]:
                warnings.append(
                    f"{invoice_id}: billed quantity exceeds "
                    f"received quantity for {sku}"
                )

    return {
        "errors": errors,
        "warnings": warnings,
    }


def main():
    data = load_company_data()
    report = validate_company_data(data)

    print("DATA VALIDATION REPORT")
    print("=" * 30)

    print(f"Errors: {len(report['errors'])}")
    for error in report["errors"]:
        print(f"[ERROR] {error}")

    print(f"\nWarnings: {len(report['warnings'])}")
    for warning in report["warnings"]:
        print(f"[WARNING] {warning}")

    if not report["errors"]:
        print("\nAll basic reference checks passed.")


if __name__ == "__main__":
    main()
