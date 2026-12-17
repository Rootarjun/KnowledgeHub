import json
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "synthetic_db"


def load_json(filename: str):
    path = DATA_DIR / filename

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def get_claims_data():
    return load_json("claims.json")


def get_policies_data():
    return load_json("policies.json")


def get_coverage_rules():
    return load_json("coverage_rules.json")


def get_rate_card():
    return load_json("rate_card.json")
