
import json
from pathlib import Path

# Project root: parent of the app directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def load_json(filename: str):
    """Load a JSON file from the project's data directory."""
    file_path = DATA_DIR / filename

    if not file_path.exists():
        raise FileNotFoundError(
            f"Required data file not found: {file_path}"
        )

    with file_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def load_company_data():
    """Load all datasets required by the AP workflow."""
    return {
        "vendors": load_json("vendors.json"),
        "purchase_orders": load_json("purchase_orders.json"),
        "goods_receipts": load_json("goods_receipts.json"),
        "invoices": load_json("invoices.json"),
        "approval_policies": load_json("approval_policies.json"),
    }
