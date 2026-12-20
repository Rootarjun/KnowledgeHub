"""Import existing .env logins once into the SQLite users table."""

import sys
from pathlib import Path

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from knowledgehub.repositories.users import add_account, authenticate_user, initialize_users_db


def main() -> None:
    config = dotenv_values(PROJECT_ROOT / ".env")
    initialize_users_db()
    count = 0
    for prefix, role in (
        ("OFFICER", "claims_officer"),
        ("REVIEWER", "claims_reviewer"),
        ("USER", "user"),
    ):
        username = config.get(f"{prefix}_USERNAME")
        password = config.get(f"{prefix}_PASSWORD")
        if not username or not password:
            continue
        try:
            add_account(username, password, role)
            count += 1
        except ValueError as error:
            existing = authenticate_user(username, password)
            if str(error) != "Username is already registered" or not existing or existing["role"] != role:
                raise RuntimeError(f"Existing {prefix} account differs from .env") from error
    print(f"Imported {count} accounts into the users database")


if __name__ == "__main__":
    main()
