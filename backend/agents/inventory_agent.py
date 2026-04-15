from pathlib import Path
import sqlite3

from .gemini_client import MODEL_NAME, generate_reasoning


DB_PATH = Path(__file__).resolve().parents[1] / "database.db"


def _fetch_stock(product: str) -> int:
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT stock FROM inventory WHERE product = ?", (product,)).fetchone()
    conn.close()
    return int(row[0]) if row else 0


def _write_stock(product: str, new_stock: int) -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        INSERT INTO inventory (product, stock)
        VALUES (?, ?)
        ON CONFLICT(product) DO UPDATE SET stock = excluded.stock
        """,
        (product, new_stock),
    )
    conn.commit()
    conn.close()


def run_inventory_agent(product: str, current_stock: int, change_qty: int, persist: bool = False) -> dict:
    actual_stock = _fetch_stock(product) if persist else current_stock
    new_stock = max(0, int(actual_stock) + int(change_qty))

    if persist:
        _write_stock(product, new_stock)

    reasoning = generate_reasoning(
        system_instruction=(
            f"You are a warehouse inventory planning agent using Google AI Studio model {MODEL_NAME}. "
            "Write a concise operational explanation in 2 sentences maximum."
        ),
        user_prompt=(
            f"Product: {product}\n"
            f"Current stock: {actual_stock}\n"
            f"Requested stock change: {change_qty}\n"
            f"New stock after update: {new_stock}\n"
            f"Persist to database: {persist}\n"
            "Explain whether this inventory adjustment is appropriate."
        ),
    )

    return {
        "new_stock": new_stock,
        "status": "updated" if persist else "simulated",
        "reasoning": reasoning,
    }
