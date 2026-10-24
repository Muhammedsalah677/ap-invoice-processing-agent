
import json
import os
from pathlib import Path


def load_checkpoints(path):
    """Load saved checkpoints. Never silently discard corrupted state."""
    path = Path(path)

    if not path.exists():
        return {}

    try:
        with path.open("r", encoding="utf-8") as file:
            checkpoints = json.load(file)
    except (json.JSONDecodeError, OSError) as exc:
        raise RuntimeError(
            f"Cannot safely read checkpoint file: {path}"
        ) from exc

    if not isinstance(checkpoints, dict):
        raise RuntimeError("Checkpoint file must contain a JSON object")

    return checkpoints


def save_checkpoints(path, checkpoints):
    """Atomically replace the checkpoint file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")

    try:
        with temp_path.open("w", encoding="utf-8") as file:
            json.dump(checkpoints, file, indent=2, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())

        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def get_checkpoint(path, invoice_id):
    return load_checkpoints(path).get(invoice_id)


def update_checkpoint(path, invoice_id, checkpoint):
    checkpoints = load_checkpoints(path)
    checkpoints[invoice_id] = checkpoint
    save_checkpoints(path, checkpoints)
