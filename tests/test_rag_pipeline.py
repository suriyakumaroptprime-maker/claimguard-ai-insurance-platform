from unittest.mock import MagicMock, patch

import numpy as np

from app.rag.chunking import MAX_CHUNK_CHARS, Chunk, chunk_policy_text
from app.rag.embeddings import EMBEDDING_MODEL
from app.rag.retrieval import retrieve_policy_chunks
from app.rag.vector_store import (
    INSERT_CHUNK_SQL,
    SEARCH_SQL,
    replace_document_chunks,
    search_policy_chunks,
)

POLICY_TEXT = """ClaimGuard Insurance Policy Document
Policy Number: MOTOR-001
1. Eligibility
Vehicle must be legally registered.
2. Coverage Rules
- Own damage from accidents is covered.
3. Claim Process
1. Report the accident/loss promptly through the insurer's claims channel.
4. Provide vehicle, driver and incident details.
5. Key Exclusions / Conditions
Fraudulent claims are excluded.
"""


def mock_connection(rows: list[dict] | None = None) -> tuple[MagicMock, MagicMock]:
    cursor = MagicMock()
    cursor.__enter__.return_value = cursor
    cursor.fetchall.return_value = rows or []
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value = cursor
    return connection, cursor


def test_chunks_follow_policy_sections() -> None:
    chunks = chunk_policy_text(POLICY_TEXT)

    assert [chunk.section for chunk in chunks] == [
        "Policy Summary",
        "1. Eligibility",
        "2. Coverage Rules",
        "3. Claim Process",
        "5. Key Exclusions / Conditions",
    ]


def test_numbered_steps_are_not_section_headings() -> None:
    claim_process = chunk_policy_text(POLICY_TEXT)[3]

    assert "1. Report the accident/loss" in claim_process.content
    assert "4. Provide vehicle, driver and incident details." in claim_process.content


def test_long_section_is_split() -> None:
    line = "Coverage wording. " * 20
    text = "2. Coverage Rules\n" + "\n".join([line] * 20)

    chunks = chunk_policy_text(text)

    assert len(chunks) > 1
    assert all(chunk.section == "2. Coverage Rules" for chunk in chunks)
    assert all(len(chunk.content) <= MAX_CHUNK_CHARS for chunk in chunks)


def test_empty_text_has_no_chunks() -> None:
    assert chunk_policy_text("  \n ") == []


def test_replace_document_chunks_deletes_then_inserts() -> None:
    connection, cursor = mock_connection()
    chunks = [Chunk("1. Eligibility", "text a"), Chunk("2. Coverage Rules", "text b")]
    embeddings = np.zeros((2, 384))

    replace_document_chunks(connection, "MOTOR-001", "MOTOR-001.pdf", chunks, embeddings)

    cursor.execute.assert_called_once()
    assert cursor.execute.call_args.args[1] == ("MOTOR-001", "MOTOR-001.pdf")
    sql, rows = cursor.executemany.call_args.args
    assert sql == INSERT_CHUNK_SQL
    assert [row[:5] for row in rows] == [
        ("MOTOR-001", "MOTOR-001.pdf", 0, "1. Eligibility", "text a"),
        ("MOTOR-001", "MOTOR-001.pdf", 1, "2. Coverage Rules", "text b"),
    ]
    assert all(row[6] == EMBEDDING_MODEL for row in rows)


def test_search_filters_by_policy_and_returns_chunks() -> None:
    row = {"chunk_id": 1, "policy_no": "MOTOR-001", "document_name": "MOTOR-001.pdf",
           "section": "2. Coverage Rules", "content": "text", "similarity": 0.812345}
    connection, cursor = mock_connection([row])
    query_embedding = np.ones(384)

    result = search_policy_chunks(connection, "MOTOR-001", query_embedding, top_k=3)

    assert result == [row | {"similarity": 0.8123}]
    sql, params = cursor.execute.call_args.args
    assert sql == SEARCH_SQL
    assert params["policy_no"] == "MOTOR-001" and params["top_k"] == 3


def test_retrieve_embeds_query_and_searches() -> None:
    connection, _ = mock_connection()
    with (
        patch("app.rag.retrieval.embed_query", return_value=np.ones(384)) as embed,
        patch("app.rag.retrieval.register_vector") as register,
        patch("app.rag.retrieval.search_policy_chunks", return_value=[]) as search,
    ):
        result = retrieve_policy_chunks("MOTOR-001", "collision damage", connect=lambda: connection)

    assert result == []
    embed.assert_called_once_with("collision damage")
    register.assert_called_once_with(connection)
    assert search.call_args.args[1] == "MOTOR-001"
