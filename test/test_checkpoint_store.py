
import json

import pytest

from app.checkpoint_store import (
    get_checkpoint,
    load_checkpoints,
    save_checkpoints,
    update_checkpoint,
)


def test_missing_checkpoint_file_returns_empty_dict(tmp_path):
    path = tmp_path / "checkpoints.json"

    assert load_checkpoints(path) == {}


def test_checkpoint_can_be_saved_and_loaded(tmp_path):
    path = tmp_path / "checkpoints.json"
    expected = {
        "INV-001": {
            "state": "COMPLETED",
            "result": {"status": "AWAITING_APPROVAL"},
        }
    }

    save_checkpoints(path, expected)

    assert load_checkpoints(path) == expected


def test_update_checkpoint_preserves_other_invoices(tmp_path):
    path = tmp_path / "checkpoints.json"

    update_checkpoint(path, "INV-001", {"state": "COMPLETED"})
    update_checkpoint(path, "INV-002", {"state": "FAILED"})

    assert get_checkpoint(path, "INV-001") == {"state": "COMPLETED"}
    assert get_checkpoint(path, "INV-002") == {"state": "FAILED"}


def test_corrupted_checkpoint_file_is_not_silently_ignored(tmp_path):
    path = tmp_path / "checkpoints.json"
    path.write_text("{not valid json", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Cannot safely read"):
        load_checkpoints(path)


def test_non_object_checkpoint_file_is_rejected(tmp_path):
    path = tmp_path / "checkpoints.json"
    path.write_text(json.dumps(["INV-001"]), encoding="utf-8")

    with pytest.raises(RuntimeError, match="JSON object"):
        load_checkpoints(path)
