"""Import the bundled sample claims into the SQLite claims store."""

import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from knowledgehub.repositories.claims import CLAIMS_DB_PATH, DATA_DIR
from migrate_policies_to_sqlite import main as migrate_policies


def main() -> None:
    migrate_policies()
    source = DATA_DIR / "claims.json"
    claims = json.loads(source.read_text(encoding="utf-8"))
    if isinstance(claims, dict):
        claims = claims["claims"]

    with sqlite3.connect(CLAIMS_DB_PATH) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS claims (
                claim_id TEXT PRIMARY KEY,
                policy_number TEXT NOT NULL REFERENCES policies(policy_number),
                incident_date TEXT NOT NULL,
                claim_status TEXT NOT NULL,
                vehicle_type TEXT NOT NULL,
                damage_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                reported_description TEXT NOT NULL,
                estimated_damage_amount REAL NOT NULL,
                assigned_team TEXT NOT NULL,
                evidence_present TEXT NOT NULL,
                evidence_missing TEXT NOT NULL
            )
        """)
        columns = {row[1] for row in connection.execute("PRAGMA table_info(claims)")}
        foreign_keys = connection.execute("PRAGMA foreign_key_list(claims)").fetchall()
        if "policy_id" in columns or not any(
            row[2] == "policies" and row[3] == "policy_number"
            and row[4] == "policy_number" for row in foreign_keys
        ):
            connection.execute("""CREATE TABLE claims_new (
                claim_id TEXT PRIMARY KEY,
                policy_number TEXT NOT NULL REFERENCES policies(policy_number),
                incident_date TEXT NOT NULL, claim_status TEXT NOT NULL,
                vehicle_type TEXT NOT NULL, damage_type TEXT NOT NULL,
                severity TEXT NOT NULL, reported_description TEXT NOT NULL,
                estimated_damage_amount REAL NOT NULL, assigned_team TEXT NOT NULL,
                evidence_present TEXT NOT NULL, evidence_missing TEXT NOT NULL)""")
            connection.execute("""INSERT INTO claims_new
                SELECT claim_id, policy_number, incident_date,
                claim_status, vehicle_type, damage_type, severity,
                reported_description, estimated_damage_amount, assigned_team,
                evidence_present, evidence_missing FROM claims""")
            connection.execute("DROP TABLE claims")
            connection.execute("ALTER TABLE claims_new RENAME TO claims")
        connection.executemany("""
            INSERT INTO claims (
                claim_id, policy_number, incident_date, claim_status,
                vehicle_type, damage_type, severity, reported_description,
                estimated_damage_amount, assigned_team, evidence_present,
                evidence_missing
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(claim_id) DO UPDATE SET
                policy_number=excluded.policy_number,
                incident_date=excluded.incident_date,
                claim_status=excluded.claim_status,
                vehicle_type=excluded.vehicle_type,
                damage_type=excluded.damage_type,
                severity=excluded.severity,
                reported_description=excluded.reported_description,
                estimated_damage_amount=excluded.estimated_damage_amount,
                assigned_team=excluded.assigned_team,
                evidence_present=excluded.evidence_present,
                evidence_missing=excluded.evidence_missing
        """, [(
            claim["claim_id"], claim["policy_number"],
            claim["incident_date"], claim["claim_status"],
            claim["vehicle_type"], claim["damage_type"],
            claim["severity"], claim["reported_description"],
            claim["estimated_damage_amount"], claim["assigned_team"],
            json.dumps(claim["evidence_present"]),
            json.dumps(claim["evidence_missing"]),
        ) for claim in claims])

        for table in (
            "coverage_rules", "coverage_rule_sets", "part_rates",
            "damage_rates", "labour_rates", "severity_multipliers",
            "rate_cards",
        ):
            connection.execute(f"DROP TABLE IF EXISTS {table}")

        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise sqlite3.IntegrityError("Claims contain invalid policy numbers")

    print(f"Imported {len(claims)} claims into {CLAIMS_DB_PATH}")


if __name__ == "__main__":
    main()
