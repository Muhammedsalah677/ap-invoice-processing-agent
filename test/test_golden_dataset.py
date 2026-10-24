
import json
from pathlib import Path

import pytest

from app.data_loader import load_company_data
from app.workflow import run_invoice


DATASET_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "golden_dataset.json"
)


with DATASET_PATH.open(encoding="utf-8") as file:
    GOLDEN_DATASET = json.load(file)


@pytest.mark.parametrize(
    "case",
    GOLDEN_DATASET,
    ids=lambda case: case["invoice_id"],
)
def test_invoice_matches_golden_dataset(case):
    data = load_company_data()

    result = run_invoice(
        case["invoice_id"],
        data,
        force_retry=True,
    )

    assert result["status"] == case["expected_status"]

    assert result["exceptions"] == case["expected_exceptions"]

    assert result["calculated_total"] == pytest.approx(
        case["expected_total"]
    )
