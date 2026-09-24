"""Retrieve the policy chunks most relevant to a claim."""

from collections.abc import Callable

import psycopg
from pgvector.psycopg import register_vector

from app.services.database import get_connection
from app.rag.embeddings import embed_query
from app.rag.vector_store import PolicyChunk, search_policy_chunks

DEFAULT_TOP_K = 6


def retrieve_policy_chunks(
    policy_no: str,
    query: str,
    top_k: int = DEFAULT_TOP_K,
    connect: Callable[[], psycopg.Connection] = get_connection,
) -> list[PolicyChunk]:
    query_embedding = embed_query(query)
    with connect() as connection:
        register_vector(connection)
        return search_policy_chunks(connection, policy_no, query_embedding, top_k)
