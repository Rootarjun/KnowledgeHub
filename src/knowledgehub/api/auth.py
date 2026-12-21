from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, ConfigDict, Field

from knowledgehub.repositories.users import add_account, authenticate_user


security = HTTPBasic()
router = APIRouter(prefix="/auth", tags=["Auth"])


class RegistrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8)


@router.post("/register", status_code=201)
def register(request: RegistrationRequest):
    try:
        return add_account(request.username, request.password)
    except ValueError as error:
        status = 409 if str(error) == "Username is already registered" else 400
        raise HTTPException(status_code=status, detail=str(error)) from error


def get_current_user(
    request: Request,
    credentials: HTTPBasicCredentials = Depends(security),
):
    account = authenticate_user(credentials.username, credentials.password)
    if account is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Basic"},
        )

    request.state.account_id = account["user_id"]
    return account


def get_staff_user(user: dict = Depends(get_current_user)):
    if user["role"] not in {"claims_officer", "claims_reviewer"}:
        raise HTTPException(status_code=403, detail="Staff access required")
    return user


def get_claim_submitter(user: dict = Depends(get_current_user)):
    if user["role"] != "user":
        raise HTTPException(status_code=403, detail="Claim submitter access required")
    return user
