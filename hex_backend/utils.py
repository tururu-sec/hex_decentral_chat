from __future__ import annotations

from typing import Any


def row_to_dict(row: Any) -> dict:
    """sqlite3.Row -> dict (совместимость со всеми версиями Python)."""
    return {k: row[k] for k in row.keys()} if hasattr(row, "keys") else dict(row)

