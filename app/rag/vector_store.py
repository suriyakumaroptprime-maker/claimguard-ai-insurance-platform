"""pgvector storage and similarity search for policy chunks."""

from typing import TypedDict

import numpy as np
import psycopg

from app.rag.chunking import Chunk
from app.rag.embeddings import EMBEDDING_DIMENSION, EMBEDDING_MODEL

# Search is always filtered to one policy (a handful of chunks), so an exact
# scan is used instead of an approximate vector index.
SCHEMA_SQL = f"""
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS policy_chunks (
    chunk_id BIGSERIAL PRIMARY KEY,
    policy_no VARCHAR(30) NOT NULL REFERENCES policies(policy_no),
    document_name VARCHAR(255) NOT NULL,
    chunk_index INTEGER NOT NULL,
    section VARCHAR(150) NOT NULL,
    content TEXT NOT NULL,
    embedding vector({EMBEDDING_DIMENSION}) NOT NULL,
    embedding_model VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (policy_no, document_name, chunk_index)
);

CREATE INDEX IF NOT EXISTS policy_chunks_policy_no_idx ON policy_chunks (policy_no);
"""

DELETE_DOCUMENT_CHUNKS_SQL = """
    DELETE FROM policy_chunks WHERE policy_no = %s AND document_name = %s
"""

INSERT_CHUNK_SQL = """
    INSERT INTO policy_chunks
        (policy_no, document_name, chunk_index, section, content, embedding, embedding_model)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
"""

SEARCH_SQL = """
    SELECT chunk_id, policy_no, document_name, section, content,
           1 - (embedding <=> %(query)s) AS similarity
    FROM policy_chunks
    WHERE policy_no = %(policy_no)s
    ORDER BY embedding <=> %(query)s
    LIMIT %(top_k)s
"""


class PolicyChunk(TypedDict):
    chunk_id: int
    policy_no: str
    document_name: str
    section: str
    content: str
    similarity: float


def create_schema(connection: psycopg.Connection) -> None:
    connection.execute(SCHEMA_SQL)


def replace_document_chunks(
    connection: psycopg.Connection,
    policy_no: str,
    document_name: str,
    chunks: list[Chunk],
    embeddings: np.ndarray,
) -> None:
    """Replace all stored chunks of one policy document (re-indexing is idempotent)."""
    rows = [
        (policy_no, document_name, index, chunk.section, chunk.content, embedding, EMBEDDING_MODEL)
        for index, (chunk, embedding) in enumerate(zip(chunks, embeddings, strict=True))
    ]
    with connection.cursor() as cursor:
        cursor.execute(DELETE_DOCUMENT_CHUNKS_SQL, (policy_no, document_name))
        cursor.executemany(INSERT_CHUNK_SQL, rows)


def search_policy_chunks(
    connection: psycopg.Connection, policy_no: str, query_embedding: np.ndarray, top_k: int
) -> list[PolicyChunk]:
    with connection.cursor() as cursor:
        cursor.execute(SEARCH_SQL, {"query": query_embedding, "policy_no": policy_no, "top_k": top_k})
        return [
            {
                "chunk_id": row["chunk_id"],
                "policy_no": row["policy_no"],
                "document_name": row["document_name"],
                "section": row["section"],
                "content": row["content"],
                "similarity": round(float(row["similarity"]), 4),
            }
            for row in cursor.fetchall()
        ]
