# Fictional AP company dataset

All records are synthetic and for development/testing only. Tax IDs are illustrative.

- vendors.json: supplier master
- purchase_orders.json: purchase orders and lines
- goods_receipts.json: quantities received (PO-450004 intentionally has no receipt)
- invoices.json: six test invoices
- approval_policies.json: example controls

Scenarios: INV-001 clean match; INV-002 price variance; INV-003 quantity exceeds receipt; INV-004 blocked vendor; INV-005 missing goods receipt; INV-006 shipping charge review.

Use `expected_scenario` only in test/evaluation code, never as agent input.
