
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from app.data_loader import load_company_data
from app.decision_engine import evaluate_invoice
from app.result_schema import validate_result
from app.checkpoint_store import (
    get_checkpoint,
    update_checkpoint,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AUDIT_DIR = PROJECT_ROOT / "logs"
AUDIT_FILE = AUDIT_DIR / "workflow_audit.jsonl"
CHECKPOINT_FILE = AUDIT_DIR / "workflow_checkpoints.json"

def write_audit_event(event):
    """Append one auditable event as a JSON Lines record."""
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)

    with AUDIT_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(event, ensure_ascii=False) + "\n")



def run_invoice(invoice_id, data=None, force_retry=False):
    """Process an invoice with checkpointing and controlled retries."""

    processed_at = datetime.now(timezone.utc).isoformat()
    start_time=time.perf_counter()
    try:
        if data is None:
            data = load_company_data()

        invoice = next(
            (
                item for item in data["invoices"]
                if item.get("invoice_id") == invoice_id
            ),
            None,
        )

        if invoice is None:
            result = {
                "invoice_id": invoice_id,
                "status": "NOT_FOUND",
                "exceptions": ["INVOICE_NOT_FOUND"],
                "processed_at": processed_at,
            }

            write_audit_event({
                "event_type": "INVOICE_NOT_FOUND",
                "invoice_id": invoice_id,
                "status": "NOT_FOUND",
                "exceptions": ["INVOICE_NOT_FOUND"],
                "processed_at": processed_at,
                "duration_ms": elapsed_ms(start_time),
            })
            return result

        previous = get_checkpoint(CHECKPOINT_FILE, invoice_id)

        # Reuse a completed decision unless an explicit retry is requested.
        if (
            previous
            and previous.get("state") == "COMPLETED"
            and not force_retry
        ):
            return previous["result"]

        update_checkpoint(CHECKPOINT_FILE, invoice_id, {
            "state": "PROCESSING",
            "started_at": processed_at,
            "updated_at": processed_at,
        })

        result = evaluate_invoice(invoice, data)
        result["processed_at"] = processed_at

        validate_result(result)

        completed_at = datetime.now(timezone.utc).isoformat()
        duration = elapsed_ms(start_time)

        event_type = (
         "INVOICE_BUSINESS_EXCEPTION"
         if result["status"] == "EXCEPTION"
          else "INVOICE_PROCESSED"
        )
        write_audit_event({
            "event_type": event_type,
            "invoice_id": invoice_id,
            "status": result["status"],
            "exceptions": result.get("exceptions", []),
            "processed_at": completed_at,
             "duration_ms": duration,
        })

        update_checkpoint(CHECKPOINT_FILE, invoice_id, {
            "state": "COMPLETED",
            "started_at": processed_at,
            "updated_at": completed_at,
            "result": result,
        })

        return result

    except Exception as exc:
        failed_at = datetime.now(timezone.utc).isoformat()

        # Best-effort checkpoint update.
        # The checkpoint system itself might be failing.
        try:
            update_checkpoint(CHECKPOINT_FILE, invoice_id, {
                "state": "FAILED",
                "updated_at": failed_at,
                "error_type": type(exc).__name__,
            })
        except Exception:
            pass

        # Best-effort audit logging.
        # A logging failure must not hide the original failure.
        try:
            write_audit_event({
                "duration_ms": elapsed_ms(start_time),
                "event_type": "INVOICE_PROCESSING_FAILED",
                "invoice_id": invoice_id,
                "error_type": type(exc).__name__,
                "processed_at": failed_at,
            })
        except Exception:
            pass

        return {
            "invoice_id": invoice_id,
            "status": "PROCESSING_ERROR",
            "exceptions": ["INTERNAL_PROCESSING_ERROR"],
            "duration_ms": elapsed_ms(start_time),
            "processed_at": failed_at,
        }
def elapsed_ms(start_time):
    return round((time.perf_counter() - start_time) * 1000, 2)


def run_all_invoices():
    """Process every invoice in the loaded dataset."""
    data = load_company_data()

    return [
        run_invoice(invoice.get("invoice_id"), data)
        for invoice in data["invoices"]
    ]


if __name__ == "__main__":
    results = run_all_invoices()

    for result in results:
        print(json.dumps(result, indent=2, ensure_ascii=False))
