import json
import sqlite3
from contextlib import closing
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "synthetic_db"
CLAIMS_DB_PATH = DATA_DIR / "claims.sqlite"


def get_claim(claim_id: str) -> dict | None:
    """Read one claim from the SQLite claims store."""
    with closing(sqlite3.connect(CLAIMS_DB_PATH)) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
        ).fetchone()

    if row is None:
        return None

    claim = dict(row)
    claim["evidence_present"] = json.loads(claim["evidence_present"])
    claim["evidence_missing"] = json.loads(claim["evidence_missing"])
    return claim


def create_claim(request) -> dict:
    """Add a claim with an allocated ID and evidence missing from the form choices."""
    from knowledgehub.schemas.claims import EVIDENCE_OPTIONS

    missing = [item for item in EVIDENCE_OPTIONS if item not in request.evidence_present]
    with closing(sqlite3.connect(CLAIMS_DB_PATH)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        policy = connection.execute(
            "SELECT 1 FROM policies WHERE policy_number = ?", (request.policy_number,)
        ).fetchone()
        if policy is None:
            raise ValueError("Policy number was not found")
        last_id = connection.execute(
            "SELECT MAX(CAST(SUBSTR(claim_id, 5) AS INTEGER)) FROM claims "
            "WHERE claim_id GLOB 'CLM-[0-9]*'"
        ).fetchone()[0] or 1000
        claim_id = f"CLM-{last_id + 1}"
        connection.execute("""INSERT INTO claims (
            claim_id, policy_number, incident_date, claim_status, vehicle_type,
            damage_type, severity, reported_description, estimated_damage_amount,
            assigned_team, evidence_present, evidence_missing
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
            claim_id, request.policy_number, request.incident_date.isoformat(),
            request.claim_status, request.vehicle_type, request.damage_type,
            request.severity, request.reported_description,
            request.estimated_damage_amount, request.assigned_team,
            json.dumps(request.evidence_present), json.dumps(missing),
        ))
    return get_claim(claim_id)


def get_policies_data():
    with closing(sqlite3.connect(CLAIMS_DB_PATH)) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute(
            "SELECT policy_number, policy_type, document_id, effective_date, expiry_date, "
            "cancelled_effective_date, insured_declared_value, deductible_inr, status FROM policies"
        )]


def load_json(filename: str):
    with (DATA_DIR / filename).open("r", encoding="utf-8") as file:
        return json.load(file)


def get_coverage_rules():
    return load_json("coverage_rules.json")


def get_rate_card():
    return load_json("rate_card.json")
