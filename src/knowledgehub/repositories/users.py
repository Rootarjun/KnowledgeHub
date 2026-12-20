"""SQLite account store for application authentication."""

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


USERS_DB_PATH = Path(__file__).resolve().parents[3] / "storage" / "auth" / "users.sqlite"
HASH_ITERATIONS = 260_000


def initialize_users_db() -> None:
    USERS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(USERS_DB_PATH)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('user', 'claims_officer', 'claims_reviewer')),
            created_at TEXT NOT NULL
        )""")
        # columns = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
        # if "user_id" not in columns:
        #     connection.execute("""CREATE TABLE users_new (
        #         user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        #         username TEXT NOT NULL UNIQUE,
        #         password_hash TEXT NOT NULL,
        #         role TEXT NOT NULL CHECK (role IN ('user', 'claims_officer', 'claims_reviewer')),
        #         created_at TEXT NOT NULL
        #     )""")
        #     connection.execute("""INSERT INTO users_new
        #         (username, password_hash, role, created_at)
        #         SELECT username, password_hash, role, created_at FROM users""")
        #     connection.execute("DROP TABLE users")
        #     connection.execute("ALTER TABLE users_new RENAME TO users")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, HASH_ITERATIONS)
    return "pbkdf2_sha256${}${}${}".format(
        HASH_ITERATIONS,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, iterations, salt, expected = encoded.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), base64.b64decode(salt), int(iterations)
        )
        return hmac.compare_digest(digest, base64.b64decode(expected))
    except (ValueError, TypeError):
        return False


def authenticate_user(username: str, password: str) -> dict | None:
    initialize_users_db()
    with closing(sqlite3.connect(USERS_DB_PATH)) as connection:
        row = connection.execute(
            "SELECT username, password_hash, role FROM users WHERE username = ?", (username,)
        ).fetchone()
    if row is None or not verify_password(password, row[1]):
        return None
    return {"user_id": row[0], "role": row[2]}


def add_account(username: str, password: str, role: str = "user") -> dict:
    """Create an account; the public registration endpoint always uses the user role."""
    username = username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,50}", username):
        raise ValueError("Username must be 3 to 50 letters, numbers, dots, hyphens, or underscores")
    if not password:
        raise ValueError("Password is required")
    if role not in {"user", "claims_officer", "claims_reviewer"}:
        raise ValueError("Invalid account role")
    initialize_users_db()
    try:
        with closing(sqlite3.connect(USERS_DB_PATH)) as connection, connection:
            connection.execute(
                "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
                (username, hash_password(password), role, datetime.now(timezone.utc).isoformat()),
            )
    except sqlite3.IntegrityError as error:
        raise ValueError("Username is already registered") from error
    return {"user_id": username, "role": role}
