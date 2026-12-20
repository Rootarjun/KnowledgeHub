import json
import sqlite3
from pathlib import Path
from unittest.mock import patch

from knowledgehub.repositories.claims import CLAIMS_DB_PATH
from knowledgehub.tools.claim_tools import get_claim_details


def test_bundled_claims_are_read_from_sqlite():
    source = Path(__file__).resolve().parents[2] / "data" / "synthetic_db" / "claims.json"
    expected = json.loads(source.read_text(encoding="utf-8"))

    with sqlite3.connect(CLAIMS_DB_PATH) as connection:
        count = connection.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    assert count == len(expected)

    with patch("knowledgehub.repositories.claims.load_json", side_effect=AssertionError("JSON read")):
        for claim in expected:
            assert get_claim_details(claim["claim_id"])["claim"] == claim
        assert get_claim_details("CLM-9999") == {
            "ok": False,
            "error_code": "CLAIM_NOT_FOUND",
        }
