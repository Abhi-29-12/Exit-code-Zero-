"""Tamper demonstration script for PaperTrail's SHA-256 hash-chained ledger."""

import argparse
from config import DB_PATH
from db import get_connection


def tamper_ledger(db_path: str | None = None) -> None:
    """Modify one ledger record's progress without updating its hash."""
    conn = get_connection(db_path or DB_PATH)
    try:
        row = conn.execute("SELECT id, truck_id, progress FROM ledger ORDER BY id ASC LIMIT 1").fetchone()
        if row is None:
            print("Ledger is empty. Run simulator.py first to record updates.")
            return

        new_progress = round(float(row["progress"]) + 15.0, 2)
        conn.execute("UPDATE ledger SET progress = ? WHERE id = ?", (new_progress, row["id"]))
        pod_row = conn.execute(
            "SELECT id, order_id, recipient FROM deliveries ORDER BY id ASC LIMIT 1"
        ).fetchone()
        if pod_row:
            conn.execute(
                "UPDATE deliveries SET recipient = ? WHERE id = ?",
                (f"{pod_row['recipient']} (tampered)", pod_row["id"]),
            )
        conn.commit()
        print(
            f"Tampered ledger entry #{row['id']} ({row['truck_id']}): "
            f"progress changed from {row['progress']} to {new_progress}."
        )
        if pod_row:
            print(
                f"Tampered POD entry #{pod_row['id']} "
                f"(order {pod_row['order_id']})."
            )
        print("Click 'Verify history' on the dashboard (or GET /api/verify) to detect the tampering.")
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Tamper one ledger entry to test detection.")
    parser.add_argument("--db", default=None, help="Path to SQLite database")
    args = parser.parse_args()
    tamper_ledger(args.db)
