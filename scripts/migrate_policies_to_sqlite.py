"""Import policies.json into the shared claims SQLite database."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from knowledgehub.repositories.claims import CLAIMS_DB_PATH, DATA_DIR


def main():
    policies = json.loads((DATA_DIR / "policies.json").read_text(encoding="utf-8"))
    if isinstance(policies, dict):
        policies = policies["policies"]
    with sqlite3.connect(CLAIMS_DB_PATH) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS policies (
            policy_id TEXT PRIMARY KEY, policy_number TEXT NOT NULL UNIQUE,
            policy_type TEXT NOT NULL, document_id TEXT NOT NULL,
            effective_date TEXT NOT NULL, expiry_date TEXT NOT NULL,
            cancelled_effective_date TEXT, insured_declared_value REAL NOT NULL,
            deductible_inr REAL NOT NULL, status TEXT NOT NULL)""")
        connection.executemany("""INSERT INTO policies VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(policy_id) DO UPDATE SET
            policy_number=excluded.policy_number, policy_type=excluded.policy_type,
            document_id=excluded.document_id, effective_date=excluded.effective_date,
            expiry_date=excluded.expiry_date, cancelled_effective_date=excluded.cancelled_effective_date,
            insured_declared_value=excluded.insured_declared_value,
            deductible_inr=excluded.deductible_inr, status=excluded.status""", [(
                p["policy_number"], p["policy_number"], p["policy_type"], p["document_id"],
                p["effective_date"], p["expiry_date"], p.get("cancelled_effective_date"),
                p["insured_declared_value"], p["deductible_inr"], p["status"]
            ) for p in policies])
    print(f"Imported {len(policies)} policies into {CLAIMS_DB_PATH}")


if __name__ == "__main__":
    main()
