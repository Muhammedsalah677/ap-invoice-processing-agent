
import json

from app import workflow
from app.data_loader import load_company_data

from app.result_schema import validate_result


def test_workflow_results_follow_schema():
    results = workflow.run_all_invoices()

    for result in results:
        assert validate_result(result) is True



def test_all_invoices_produce_expected_outcomes(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "AUDIT_DIR", tmp_path)
    monkeypatch.setattr(
        workflow, "AUDIT_FILE", tmp_path / "workflow_audit.jsonl"
    )
    monkeypatch.setattr(
        workflow, "CHECKPOINT_FILE", tmp_path / "workflow_checkpoints.json"
    )

    results = workflow.run_all_invoices()
    statuses = {
        result["invoice_id"]: result["status"]
        for result in results
    }

    assert statuses == {
        "INV-001": "AWAITING_APPROVAL",
        "INV-002": "EXCEPTION",
        "INV-003": "EXCEPTION",
        "INV-004": "EXCEPTION",
        "INV-005": "EXCEPTION",
        "INV-006": "EXCEPTION",
    }

    audit_lines = (
        tmp_path / "workflow_audit.jsonl"
    ).read_text(encoding="utf-8").splitlines()

    assert len(audit_lines) == 6

    for line in audit_lines:
        event = json.loads(line)
        assert event["event_type"] in {
          "INVOICE_PROCESSED",
           "INVOICE_BUSINESS_EXCEPTION",
         }
        assert isinstance(event["duration_ms"], (int, float))
        assert event["duration_ms"] >= 0
        assert event["invoice_id"]
        assert event["status"]


def test_missing_invoice_returns_not_found(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "AUDIT_DIR", tmp_path)
    monkeypatch.setattr(
        workflow, "AUDIT_FILE", tmp_path / "workflow_audit.jsonl"
    )

    result = workflow.run_invoice("INV-DOES-NOT-EXIST")

    assert result["status"] == "NOT_FOUND"
    assert "INVOICE_NOT_FOUND" in result["exceptions"]


def test_result_has_processing_timestamp():
    data = load_company_data()
    result = workflow.run_invoice("INV-001", data)

    assert result["processed_at"]
def test_completed_invoice_is_reused_without_duplicate_audit(
    tmp_path, monkeypatch
):
    audit_file = tmp_path / "audit.jsonl"
    checkpoint_file = tmp_path / "checkpoints.json"

    monkeypatch.setattr(workflow, "AUDIT_DIR", tmp_path)
    monkeypatch.setattr(workflow, "AUDIT_FILE", audit_file)
    monkeypatch.setattr(workflow, "CHECKPOINT_FILE", checkpoint_file)

    data = load_company_data()

    first = workflow.run_invoice("INV-001", data)
    second = workflow.run_invoice("INV-001", data)

    assert first == second
    assert len(audit_file.read_text(encoding="utf-8").splitlines()) == 1
def test_evaluation_failure_returns_processing_error(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(workflow, "AUDIT_DIR", tmp_path)
    monkeypatch.setattr(
        workflow, "AUDIT_FILE", tmp_path / "workflow_audit.jsonl"
    )
    monkeypatch.setattr(
        workflow, "CHECKPOINT_FILE",
        tmp_path / "workflow_checkpoints.json"
    )

    data = load_company_data()

    def fail_evaluation(invoice, company_data):
        raise RuntimeError("Simulated evaluation failure")

    monkeypatch.setattr(workflow, "evaluate_invoice", fail_evaluation)

    result = workflow.run_invoice("INV-001", data)

    assert result["status"] == "PROCESSING_ERROR"
    assert result["exceptions"] == ["INTERNAL_PROCESSING_ERROR"]

    checkpoint = workflow.get_checkpoint(
        workflow.CHECKPOINT_FILE, "INV-001"
    )
    assert checkpoint["state"] == "FAILED"

    events = [
        json.loads(line)
        for line in (
            tmp_path / "workflow_audit.jsonl"
        ).read_text(encoding="utf-8").splitlines()
    ]
    assert any(
        event["event_type"] == "INVOICE_PROCESSING_FAILED"
        for event in events
    )
def test_checkpoint_failure_does_not_crash_error_handler(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(workflow, "AUDIT_DIR", tmp_path)
    monkeypatch.setattr(
        workflow, "AUDIT_FILE", tmp_path / "workflow_audit.jsonl"
    )
    monkeypatch.setattr(
        workflow, "CHECKPOINT_FILE",
        tmp_path / "workflow_checkpoints.json"
    )

    data = load_company_data()

    def fail_evaluation(invoice, company_data):
        raise RuntimeError("Simulated evaluation failure")

    def fail_checkpoint(*args, **kwargs):
        raise OSError("Simulated checkpoint storage failure")

    monkeypatch.setattr(workflow, "evaluate_invoice", fail_evaluation)
    monkeypatch.setattr(workflow, "update_checkpoint", fail_checkpoint)

    result = workflow.run_invoice("INV-001", data)

    assert result["status"] == "PROCESSING_ERROR"
    assert result["exceptions"] == ["INTERNAL_PROCESSING_ERROR"]
def test_audit_event_contains_duration(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "AUDIT_DIR", tmp_path)
    monkeypatch.setattr(
        workflow, "AUDIT_FILE", tmp_path / "workflow_audit.jsonl"
    )
    monkeypatch.setattr(
        workflow, "CHECKPOINT_FILE",
        tmp_path / "workflow_checkpoints.json"
    )

    data = load_company_data()
    workflow.run_invoice("INV-001", data)

    events = [
        json.loads(line)
        for line in (
            tmp_path / "workflow_audit.jsonl"
        ).read_text(encoding="utf-8").splitlines()
    ]

    assert len(events) == 1
    assert events[0]["event_type"] == "INVOICE_PROCESSED"
    assert isinstance(events[0]["duration_ms"], (int, float))
    assert events[0]["duration_ms"] >= 0
def test_business_exception_has_distinct_audit_event(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(workflow, "AUDIT_DIR", tmp_path)
    monkeypatch.setattr(
        workflow, "AUDIT_FILE", tmp_path / "workflow_audit.jsonl"
    )
    monkeypatch.setattr(
        workflow, "CHECKPOINT_FILE",
        tmp_path / "workflow_checkpoints.json"
    )

    data = load_company_data()
    workflow.run_invoice("INV-004", data)

    events = [
        json.loads(line)
        for line in (
            tmp_path / "workflow_audit.jsonl"
        ).read_text(encoding="utf-8").splitlines()
    ]

    assert len(events) == 1
    assert events[0]["event_type"] == "INVOICE_BUSINESS_EXCEPTION"
    assert events[0]["status"] == "EXCEPTION"
    assert isinstance(events[0]["duration_ms"], (int, float))
    assert events[0]["duration_ms"] >= 0

def test_failed_invoice_can_be_retried(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(workflow, "AUDIT_DIR", tmp_path)
    monkeypatch.setattr(
        workflow, "AUDIT_FILE", tmp_path / "workflow_audit.jsonl"
    )
    monkeypatch.setattr(
        workflow, "CHECKPOINT_FILE",
        tmp_path / "workflow_checkpoints.json"
    )

    data = load_company_data()

    # Simulate an invoice that failed during a previous attempt.
    workflow.update_checkpoint(
        workflow.CHECKPOINT_FILE,
        "INV-001",
        {
            "state": "FAILED",
            "error_type": "RuntimeError",
        },
    )

    result = workflow.run_invoice("INV-001", data)

    assert result["status"] == "AWAITING_APPROVAL"

    checkpoint = workflow.get_checkpoint(
        workflow.CHECKPOINT_FILE, "INV-001"
    )
    assert checkpoint["state"] == "COMPLETED"
    assert checkpoint["result"]["status"] == "AWAITING_APPROVAL"
