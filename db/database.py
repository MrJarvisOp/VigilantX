from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parent / "vigilantx.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                step INTEGER,
                hour_of_day INTEGER,
                type_encoded INTEGER,
                amount REAL,
                oldbalance_orig REAL,
                newbalance_orig REAL,
                balance_diff_orig REAL,
                oldbalance_dest REAL,
                newbalance_dest REAL,
                balance_diff_dest REAL,
                risk_score REAL NOT NULL,
                is_flagged INTEGER NOT NULL DEFAULT 0,
                actual_fraud INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS investigations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transaction_id INTEGER NOT NULL,
                top_drivers TEXT,
                matched_policies TEXT,
                sar_report TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (transaction_id) REFERENCES transactions(id)
            );
            """
        )
        conn.commit()


if __name__ == "__main__":
    init_db()
    print(f"Initialized SQLite DB at: {DB_PATH}")