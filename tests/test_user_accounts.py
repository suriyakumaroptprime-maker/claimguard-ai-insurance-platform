import csv
from pathlib import Path
from unittest.mock import MagicMock

from app.services.passwords import generate_password, hash_password, verify_password
from database.create_user_accounts import (
    CSV_COLUMNS,
    STAFF_ACCOUNTS,
    create_accounts,
    export_csv,
    planned_accounts,
)


def test_generated_password_meets_rules() -> None:
    password = generate_password()

    assert len(password) == 16
    assert any(c.islower() for c in password) and any(c.isupper() for c in password)
    assert any(c.isdigit() for c in password) and any(not c.isalnum() for c in password)
    assert not set(password) & set("\"',\\ ")
    assert generate_password() != password


def test_hash_and_verify() -> None:
    stored = hash_password("S3cret!pass")

    assert stored.startswith("scrypt$")
    assert "S3cret!pass" not in stored
    assert verify_password("S3cret!pass", stored) is True
    assert verify_password("wrong", stored) is False
    assert hash_password("S3cret!pass") != stored  # random salt


def test_verify_rejects_malformed_hash() -> None:
    assert verify_password("x", "not-a-hash") is False
    assert verify_password("x", "bcrypt$1$2$3$c2FsdA==$aGFzaA==") is False


def test_planned_accounts_use_customer_emails_and_staff() -> None:
    connection = MagicMock()
    connection.execute.return_value.fetchall.return_value = [
        {"customer_id": "CUS-H001", "full_name": "Arun Kumar", "email": "arun.kumar@example.com"},
    ]

    accounts = planned_accounts(connection)

    assert accounts[0] == {"username": "arun.kumar@example.com", "role": "policyholder",
                           "customer_id": "CUS-H001", "full_name": "Arun Kumar"}
    staff = accounts[1:]
    assert [a["username"] for a in staff] == [a["username"] for a in STAFF_ACCOUNTS]
    assert {a["role"] for a in staff} == {"admin", "executive"}
    assert all(a["customer_id"] is None for a in staff)


def test_create_accounts_stores_hash_and_skips_existing() -> None:
    connection = MagicMock()
    new, existing = MagicMock(rowcount=1), MagicMock(rowcount=0)
    connection.execute.side_effect = [new, existing]
    accounts = [
        {"username": "a@example.com", "role": "policyholder", "customer_id": "C1", "full_name": "A"},
        {"username": "AD-901-CLAIMGUARD", "role": "admin", "customer_id": None, "full_name": "B"},
    ]

    created = create_accounts(connection, accounts)

    assert [a["username"] for a in created] == ["a@example.com"]
    params = connection.execute.call_args_list[0].args[1]
    assert params[0] == "a@example.com"
    assert verify_password(created[0]["password"], params[1])


def test_export_csv(tmp_path: Path) -> None:
    path = tmp_path / "credentials.csv"
    export_csv([{"username": "AD-901-CLAIMGUARD", "password": "Ab1!xyz", "role": "admin",
                 "customer_id": None, "full_name": "Demo"}], path)

    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert list(rows[0]) == CSV_COLUMNS
    assert rows[0]["customer_id"] == "" and rows[0]["password"] == "Ab1!xyz"
