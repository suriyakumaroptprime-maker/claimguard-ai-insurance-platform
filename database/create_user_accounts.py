"""Create login accounts on Render PostgreSQL and export the new credentials to CSV.

- Policyholders: one account per customer; username = customer email.
- Admins and executives: demo accounts.

Only password hashes are stored in the database. Plain-text passwords exist
only in the exported CSV, which must not be committed.
Existing usernames are skipped, so the script is safe to re-run.

Run from the project root:
    uv run python -m database.create_user_accounts
"""

import csv
from pathlib import Path

import psycopg

from app.services.database import get_connection
from app.services.passwords import generate_password, hash_password

OUTPUT_FILE = Path(__file__).resolve().parent / "user_credentials.csv"
CSV_COLUMNS = ["username", "password", "role", "customer_id", "full_name"]

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user_accounts (
    user_id BIGSERIAL PRIMARY KEY,
    username VARCHAR(255) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('policyholder', 'admin', 'executive')),
    customer_id VARCHAR(30) UNIQUE REFERENCES customers(customer_id),
    full_name VARCHAR(150) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- Only policyholder accounts are linked to a customer.
    CHECK ((role = 'policyholder') = (customer_id IS NOT NULL))
);
"""

CUSTOMERS_SQL = "SELECT customer_id, full_name, email FROM customers ORDER BY customer_id"

INSERT_SQL = """
    INSERT INTO user_accounts (username, password_hash, role, customer_id, full_name)
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (username) DO NOTHING
"""

# Demo staff accounts; usernames follow the ID formats shown on the login pages.
STAFF_ACCOUNTS = [
    {"username": "AD-901-CLAIMGUARD", "role": "admin", "full_name": "Demo Administrator One"},
    {"username": "AD-902-CLAIMGUARD", "role": "admin", "full_name": "Demo Administrator Two"},
    {"username": "EM-119-STRATEGY", "role": "executive", "full_name": "Demo Operations Executive One"},
    {"username": "EM-120-STRATEGY", "role": "executive", "full_name": "Demo Operations Executive Two"},
]


def planned_accounts(connection: psycopg.Connection) -> list[dict]:
    policyholders = [
        {
            "username": row["email"],
            "role": "policyholder",
            "customer_id": row["customer_id"],
            "full_name": row["full_name"],
        }
        for row in connection.execute(CUSTOMERS_SQL).fetchall()
    ]
    staff = [account | {"customer_id": None} for account in STAFF_ACCOUNTS]
    return policyholders + staff


def create_accounts(connection: psycopg.Connection, accounts: list[dict]) -> list[dict]:
    """Insert accounts; return the ones actually created, with plain-text passwords."""
    created = []
    for account in accounts:
        password = generate_password()
        cursor = connection.execute(
            INSERT_SQL,
            (account["username"], hash_password(password), account["role"],
             account["customer_id"], account["full_name"]),
        )
        if cursor.rowcount == 1:
            created.append(account | {"password": password})
    return created


def export_csv(accounts: list[dict], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for account in accounts:
            writer.writerow({column: account[column] or "" for column in CSV_COLUMNS})


def main() -> None:
    with get_connection() as connection:
        connection.execute(SCHEMA_SQL)
        created = create_accounts(connection, planned_accounts(connection))
        if not created:
            print("No new accounts: every username already exists. CSV not changed.")
            return
        # Write the CSV before committing, so passwords are never stored without an export.
        export_csv(created, OUTPUT_FILE)
        connection.commit()

    print(f"Created {len(created)} accounts. Credentials exported to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
