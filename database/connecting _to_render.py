from pathlib import Path
import os

import psycopg
from dotenv import load_dotenv


# ---------------------------------------------------------
# Paths
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

ENV_FILE = PROJECT_ROOT / ".env"
SQL_FILE = Path(__file__).resolve().parent / "claimguard_seed.sql"


# ---------------------------------------------------------
# Load environment variables
# ---------------------------------------------------------

load_dotenv(ENV_FILE)

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL not found in .env"
    )


# ---------------------------------------------------------
# Validate SQL file
# ---------------------------------------------------------

if not SQL_FILE.exists():
    raise FileNotFoundError(
        f"SQL file not found: {SQL_FILE}"
    )


# ---------------------------------------------------------
# Read SQL
# ---------------------------------------------------------

sql = SQL_FILE.read_text(encoding="utf-8")

if not sql.strip():
    raise RuntimeError(
        "claimguard_seed.sql is empty"
    )


# ---------------------------------------------------------
# Connect + execute
# ---------------------------------------------------------

print("Connecting to Render PostgreSQL...")

try:
    with psycopg.connect(DATABASE_URL) as connection:

        print("Connected successfully.")
        print(f"Executing: {SQL_FILE}")

        with connection.cursor() as cursor:
            cursor.execute(sql)

        connection.commit()

        print("\n✅ Database seed completed successfully.")

except Exception as error:
    print("\n❌ Database seed failed.")
    print(f"Error: {error}")
    raise