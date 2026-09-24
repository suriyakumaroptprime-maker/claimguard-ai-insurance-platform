from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

import app.main as api
from app.api import auth
from app.services.passwords import hash_password

SECRET = "test-secret-" + "x" * 40
PASSWORD = "Str0ng!Passw0rd"
ACCOUNTS = {
    "rohit.sharma@example.com": {
        "user_id": 1, "username": "rohit.sharma@example.com", "password_hash": hash_password(PASSWORD),
        "role": "policyholder", "customer_id": "CUS-M001", "full_name": "Rohit Sharma", "is_active": True,
    },
    "AD-901-CLAIMGUARD": {
        "user_id": 2, "username": "AD-901-CLAIMGUARD", "password_hash": hash_password(PASSWORD),
        "role": "admin", "customer_id": None, "full_name": "Demo Administrator One", "is_active": True,
    },
    "disabled@example.com": {
        "user_id": 3, "username": "disabled@example.com", "password_hash": hash_password(PASSWORD),
        "role": "policyholder", "customer_id": "CUS-X", "full_name": "Disabled", "is_active": False,
    },
}


class FakeAccounts:
    def find(self, username):
        return ACCOUNTS.get(username)


@pytest.fixture
def client(monkeypatch) -> TestClient:
    monkeypatch.setattr(auth, "get_jwt_secret", lambda: SECRET)
    api.app.dependency_overrides[auth.get_account_repository] = FakeAccounts
    yield TestClient(api.app)
    api.app.dependency_overrides.clear()


def login(client: TestClient, username: str, password: str = PASSWORD, role: str = "policyholder"):
    return client.post("/auth/login", json={"username": username, "password": password, "role": role})


def test_login_sets_httponly_session_cookie(client) -> None:
    response = login(client, "rohit.sharma@example.com")

    assert response.status_code == 200
    assert response.json() == {"username": "rohit.sharma@example.com", "role": "policyholder",
                               "full_name": "Rohit Sharma", "customer_id": "CUS-M001"}
    cookie = response.headers["set-cookie"]
    assert auth.SESSION_COOKIE in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert "password_hash" not in response.text


def test_me_returns_signed_in_user(client) -> None:
    login(client, "AD-901-CLAIMGUARD", role="admin")

    response = client.get("/auth/me")

    assert response.status_code == 200
    assert response.json()["role"] == "admin"


@pytest.mark.parametrize(
    ("username", "password", "role"),
    [
        ("rohit.sharma@example.com", "wrong-password", "policyholder"),
        ("nobody@example.com", PASSWORD, "policyholder"),
        ("rohit.sharma@example.com", PASSWORD, "admin"),  # right password, wrong portal
        ("disabled@example.com", PASSWORD, "policyholder"),
    ],
)
def test_login_failures_share_one_message(client, username, password, role) -> None:
    response = login(client, username, password, role)

    assert response.status_code == 401
    assert response.json()["detail"] == auth.INVALID_CREDENTIALS
    assert "set-cookie" not in response.headers


def test_invalid_role_is_rejected(client) -> None:
    assert login(client, "rohit.sharma@example.com", role="superuser").status_code == 422


def test_me_without_session(client) -> None:
    assert client.get("/auth/me").status_code == 401


def test_me_with_tampered_or_expired_token(client) -> None:
    client.cookies.set(auth.SESSION_COOKIE, "not-a-token")
    assert client.get("/auth/me").status_code == 401

    expired = jwt.encode(
        {"sub": "rohit.sharma@example.com", "role": "policyholder",
         "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        SECRET, algorithm=auth.TOKEN_ALGORITHM,
    )
    client.cookies.set(auth.SESSION_COOKIE, expired)
    assert client.get("/auth/me").status_code == 401


def test_logout_clears_cookie(client) -> None:
    login(client, "rohit.sharma@example.com")

    response = client.post("/auth/logout")

    assert response.status_code == 204
    assert client.get("/auth/me").status_code == 401


def test_cors_allows_frontend_with_credentials(client) -> None:
    response = client.options(
        "/auth/login",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST"},
    )

    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.headers["access-control-allow-credentials"] == "true"
