
from app.data_loader import load_company_data


def match_invoice(invoice, purchase_orders, receipts, tolerance_percent=2.0):
    """Compare an invoice against its PO and goods receipts."""

    errors = []

    po = next(
        (
            item for item in purchase_orders
            if item["po_id"] == invoice["po_id"]
        ),
        None,
    )

    if po is None:
        return {
            "invoice_id": invoice["invoice_id"],
            "matched": False,
            "errors": ["PURCHASE_ORDER_NOT_FOUND"],
            "lines": [],
        }

    if po["vendor_id"] != invoice["vendor_id"]:
        errors.append("VENDOR_MISMATCH")

    if po["currency"] != invoice["currency"]:
        errors.append("CURRENCY_MISMATCH")

    matching_receipts = [
        receipt for receipt in receipts
        if receipt["po_id"] == po["po_id"]
        and receipt["status"] == "RECEIVED"
    ]

    po_lines = {
        line["sku"]: line
        for line in po["lines"]
    }

    received_quantities = {}

    for receipt in matching_receipts:
        for line in receipt["lines"]:
            sku = line["sku"]
            received_quantities[sku] = (
                received_quantities.get(sku, 0)
                + line["qty_received"]
            )

    if not matching_receipts:
        errors.append("GOODS_RECEIPT_MISSING")

    line_results = []

    for line in invoice["lines"]:
        sku = line["sku"]
        po_line = po_lines.get(sku)

        if po_line is None:
            errors.append(f"SKU_NOT_ON_PO:{sku}")
            continue

        billed_qty = line["qty"]
        ordered_qty = po_line["qty"]
        received_qty = received_quantities.get(sku, 0)

        billed_price = float(line["unit_price"])
        po_price = float(po_line["unit_price"])

        if po_price == 0:
            price_variance = None
            price_ok = billed_price == 0
        else:
            price_variance = (
                abs(billed_price - po_price)
                / abs(po_price)
                * 100
            )
            price_ok = price_variance <= tolerance_percent

        qty_order_ok = billed_qty <= ordered_qty
        qty_received_ok = billed_qty <= received_qty

        if not qty_order_ok:
            errors.append(f"QUANTITY_EXCEEDS_ORDER:{sku}")

        if not qty_received_ok:
            errors.append(f"QUANTITY_EXCEEDS_RECEIPT:{sku}")

        if not price_ok:
            errors.append(f"PRICE_VARIANCE:{sku}")

        line_results.append({
            "sku": sku,
            "billed_qty": billed_qty,
            "ordered_qty": ordered_qty,
            "received_qty": received_qty,
            "billed_unit_price": billed_price,
            "po_unit_price": po_price,
            "price_variance_percent": price_variance,
            "quantity_order_ok": qty_order_ok,
            "quantity_received_ok": qty_received_ok,
            "price_ok": price_ok,
        })

    return {
        "invoice_id": invoice["invoice_id"],
        "matched": not errors,
        "errors": errors,
        "lines": line_results,
    }


def main():
    data = load_company_data()

    for invoice in data["invoices"]:
        result = match_invoice(
            invoice,
            data["purchase_orders"],
            data["goods_receipts"],
            data["approval_policies"]["price_variance_tolerance_percent"],
        )

        print(f"\nInvoice: {result['invoice_id']}")
        print(f"Matched: {result['matched']}")

        for error in result["errors"]:
            print(f"  [EXCEPTION] {error}")


if __name__ == "__main__":
    main()
