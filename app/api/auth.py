"""Login for the frontend: verifies user_accounts and issues a session cookie (JWT)."""

import os
from datetime import datetime, timedelta, timezone
from functools import cache
from typing import Annotated, Any, Literal

import jwt
from dotenv import load_dotenv
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel

from app.services.database import ENV_FILE, get_connection
from app.services.passwords import hash_password, verify_password

SESSION_COOKIE = "claimguard_session"
TOKEN_ALGORITHM = "HS256"
SESSION_MINUTES = 60
INVALID_CREDENTIALS = "Invalid username or password."

Role = Literal["policyholder", "admin", "executive"]

FIND_ACCOUNT_SQL = """
    SELECT user_id, username, password_hash, role, customer_id, full_name, is_active
    FROM user_accounts
    WHERE username = %s
"""


class LoginRequest(BaseModel):
    username: str
    password: str
    role: Role


class CurrentUser(BaseModel):
    username: str
    role: Role
    full_name: str
    customer_id: str | None


@cache
def get_jwt_secret() -> str:
    load_dotenv(ENV_FILE)
    secret = os.getenv("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET is not set in .env")
    return secret


def cookie_secure() -> bool:
    # Must be true when served over HTTPS; false for local http://localhost.
    return os.getenv("COOKIE_SECURE", "false").lower() == "true"


class AccountRepository:
    def find(self, username: str) -> dict[str, Any] | None:
        with get_connection() as connection:
            return connection.execute(FIND_ACCOUNT_SQL, (username,)).fetchone()


def get_account_repository() -> AccountRepository:
    return AccountRepository()


Accounts = Annotated[AccountRepository, Depends(get_account_repository)]

# Verifying against a dummy hash keeps response time the same for unknown usernames.
_DUMMY_HASH = hash_password("dummy-password-for-timing")


def authenticate(accounts: AccountRepository, request: LoginRequest) -> dict[str, Any] | None:
    account = accounts.find(request.username.strip())
    password_ok = verify_password(request.password, account["password_hash"] if account else _DUMMY_HASH)
    if account is None or not password_ok:
        return None
    if not account["is_active"] or account["role"] != request.role:
        return None
    return account


def create_session_token(account: dict[str, Any]) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": account["username"],
        "role": account["role"],
        "iat": now,
        "exp": now + timedelta(minutes=SESSION_MINUTES),
    }
    return jwt.encode(claims, get_jwt_secret(), algorithm=TOKEN_ALGORITHM)


def current_user(
    accounts: Accounts,
    session: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> CurrentUser:
    if not session:
        raise HTTPException(status_code=401, detail="Not signed in.")
    try:
        claims = jwt.decode(session, get_jwt_secret(), algorithms=[TOKEN_ALGORITHM])
    except jwt.PyJWTError as error:
        raise HTTPException(status_code=401, detail="Session expired or invalid.") from error

    account = accounts.find(claims["sub"])
    if account is None or not account["is_active"] or account["role"] != claims["role"]:
        raise HTTPException(status_code=401, detail="Session expired or invalid.")
    return CurrentUser(**{key: account[key] for key in CurrentUser.model_fields})


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(request: LoginRequest, response: Response, accounts: Accounts) -> CurrentUser:
    account = authenticate(accounts, request)
    if account is None:
        raise HTTPException(status_code=401, detail=INVALID_CREDENTIALS)

    response.set_cookie(
        SESSION_COOKIE,
        create_session_token(account),
        max_age=SESSION_MINUTES * 60,
        httponly=True,
        secure=cookie_secure(),
        samesite="lax",
    )
    return CurrentUser(**{key: account[key] for key in CurrentUser.model_fields})


@router.get("/me")
def me(user: Annotated[CurrentUser, Depends(current_user)]) -> CurrentUser:
    return user


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, httponly=True, secure=cookie_secure(), samesite="lax")
