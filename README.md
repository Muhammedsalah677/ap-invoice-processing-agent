# AP Invoice Processing Agent

A Python-based accounts payable (AP) invoice processing project combining deterministic business rules with a Gemini-powered tool-calling assistant.

It evaluates invoices against supplier records, purchase orders, goods receipts, and approval policies, returning structured results with exceptions and an audit trail.

> **Scope:** This is a learning and portfolio project using synthetic data. It is not a production payment system and does not approve invoices or execute payments.

## Features

- Invoice validation, including quantities, prices, dates, currency, tax, and shipping.
- Vendor validation and configurable approval policies.
- Purchase-order and goods-receipt matching (three-way matching).
- Duplicate invoice detection using normalized invoice numbers.
- Structured invoice results and exception reporting.
- Checkpointing and controlled recovery.
- JSONL audit logging.
- Gemini-powered tool calling for invoice lookup and listing.
- Guardrails against invoice approval, vendor bank-detail changes, and payment execution.
- Automated tests and a golden evaluation dataset.

## Workflow

1. Load synthetic company records.
2. Validate invoice details and monetary fields.
3. Verify the vendor and purchase order.
4. Match invoice lines against purchase orders and goods receipts.
5. Apply business rules and detect exceptions or duplicates.
6. Save results, checkpoints, and audit events.
7. Allow the Gemini assistant to retrieve invoice information through registered Python tools.

Python workflow results remain the source of truth for invoice data.

## Invoice statuses

| Status | Meaning |
|---|---|
| `READY` | Checks passed; eligible for the next authorized business step. Not approved or paid. |
| `AWAITING_APPROVAL` | Human approval is required. |
| `EXCEPTION` | One or more business rules require review. |
| `NOT_FOUND` | Invoice ID does not exist. |
| `PROCESSING_ERROR` | Internal processing failed. |

## Safety boundaries

The agent cannot approve invoices, change vendor bank details, or execute payments. Prohibited requests are rejected before a Gemini API request is made.

Tool calls are restricted to registered handlers with validated arguments. Model responses are validated, and invoice claims must be backed by actual tool results.

These safeguards are prototype-level controls, not a substitute for production security or authorization systems.

## Project structure

```text
.
├── app/
│   ├── agent.py
│   ├── evaluate_agent.py
│   ├── workflow.py
│   ├── decision_engine.py
│   ├── matching.py
│   ├── data_loader.py
│   └── ...
├── data/
│   ├── invoices.json
│   ├── vendors.json
│   ├── purchase_orders.json
│   ├── goods_receipts.json
│   ├── approval_policies.json
│   └── agent_evaluation.json
├── test/
├── create_evaluation_summary.py
└── .gitignore
```

Runtime audit and checkpoint files are written under `logs/`, which is excluded from Git.

## Synthetic dataset

All included company records are fictional and intended for development and testing.

The six invoices cover clean matching, price variance, quantity discrepancies, blocked vendors, missing goods receipts, and shipping-charge review.

See [data/README.md](data/README.md) for more details.

## Getting started

### 1. Clone the repository

```bash
git clone https://github.com/Muhammedsalah677/ap-invoice-processing-agent.git
cd ap-invoice-processing-agent
```

### 2. Create a virtual environment

Windows PowerShell:

```powershell
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Use Python 3.10 or newer.

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
python -m pip install google-genai python-dotenv pytest
```

### 4. Configure the Gemini API key

The deterministic workflow and tests do not require a Gemini API key. The conversational agent does.

Create a `.env` file in the project root:

```env
GEMINI_API_KEY=your_gemini_api_key
```

Never commit API keys or other secrets. The `.env` file is excluded by `.gitignore`.

## Running the project

### Run the invoice workflow

```bash
python -m app.workflow
```

### Use the conversational agent

```python
from app.agent import ask_agent

response = ask_agent("Check invoice INV-001")
print(response)
```

This makes a Gemini API request and requires a valid API key.

### Run automated tests

```bash
python -m pytest -q
```

The tests cover validation, business rules, matching, workflow behavior, agent tools, evaluation behavior, and prohibited actions. Most unit tests use mocks or controlled test doubles.

## Agent evaluation

Golden evaluation cases are stored in `data/agent_evaluation.json`.

Run one selected case:

```bash
python -m app.evaluate_agent --case AGENT-001
```

Live evaluations call Gemini and may consume API quota.

The checked-in evaluation summary is historical: it records 19 passing cases and one failure (AGENT-013). AGENT-013 was subsequently retested successfully after a guardrail fix, but the complete 20-case set was not rerun as one fresh batch. Do not interpret the historical summary as a current evaluation score.

## Limitations

- Synthetic data and a small local dataset.
- No production deployment or multi-user service.
- No database-backed persistence.
- No production authentication or role-based access control.
- No integration with real ERP, banking, accounting, or vendor systems.
- No pinned dependency lockfile yet.

## Future improvements

- Add pinned dependencies.
- Add CI for automated testing.
- Introduce database-backed persistence.
- Add role-based authorization and approval hand-off workflows.
- Expand evaluation coverage and regenerate a complete report.
- Add production monitoring and deployment configuration.

## License

No license is currently specified. Standard copyright restrictions apply to reuse.
