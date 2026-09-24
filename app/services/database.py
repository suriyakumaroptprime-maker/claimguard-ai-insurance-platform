"""PostgreSQL connection helper. DATABASE_URL is loaded from .env."""

import os
from contextlib import AbstractContextManager
from functools import cache
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

# Opening a connection to Render takes seconds, so connections are pooled and reused.
POOL_MIN_SIZE = 1
POOL_MAX_SIZE = 10
POOL_TIMEOUT_SECONDS = 15
POOL_MAX_IDLE_SECONDS = 120


class DatabaseConfigError(RuntimeError):
    """Raised when DATABASE_URL is not configured."""


def get_database_url() -> str:
    load_dotenv(ENV_FILE)
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise DatabaseConfigError("DATABASE_URL is not set in .env")
    return database_url


@cache
def get_pool() -> ConnectionPool:
    return ConnectionPool(
        get_database_url(),
        kwargs={"row_factory": dict_row, "keepalives": 1, "keepalives_idle": 30},
        min_size=POOL_MIN_SIZE,
        max_size=POOL_MAX_SIZE,
        timeout=POOL_TIMEOUT_SECONDS,
        max_idle=POOL_MAX_IDLE_SECONDS,
        open=True,
    )


def get_connection() -> AbstractContextManager[psycopg.Connection]:
    """Borrow a pooled connection: `with get_connection() as connection: ...`.

    On exit the transaction is committed (or rolled back on error) and the
    connection returns to the pool.
    """
    return get_pool().connection()
