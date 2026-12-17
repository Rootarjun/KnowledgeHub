import os
import secrets

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from dotenv import load_dotenv

load_dotenv()

security = HTTPBasic()


def get_current_user(
    credentials: HTTPBasicCredentials = Depends(security),
):
    accounts = {
        os.getenv("OFFICER_USERNAME"): {
            "password": os.getenv("OFFICER_PASSWORD"),
            "role": "claims_officer",
        },
        os.getenv("REVIEWER_USERNAME"): {
            "password": os.getenv("REVIEWER_PASSWORD"),
            "role": "claims_reviewer",
        },
    }

    account = accounts.get(credentials.username)

    if (
        account is None
        or not account["password"]
        or not secrets.compare_digest(
            credentials.password,
            account["password"],
        )
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Basic"},
        )

    return {
        "user_id": credentials.username,
        "role": account["role"],
    }