
import json
import pytest

from app import data_loader


def test_load_json_reports_corrupted_json(tmp_path, monkeypatch):
    monkeypatch.setattr(data_loader, "DATA_DIR", tmp_path)

    (tmp_path / "vendors.json").write_text(
        '{"vendors": ',
        encoding="utf-8",
    )

    with pytest.raises(json.JSONDecodeError):
        data_loader.load_json("vendors.json")
