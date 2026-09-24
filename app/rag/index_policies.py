"""Index policy PDFs into pgvector.

Run from the project root:
    uv run python -m app.rag.index_policies
"""

import logging
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

from app.services.database import get_connection
from app.services.text_extraction import DocumentReadError, extract_text
from app.rag.chunking import chunk_policy_text
from app.rag.embeddings import embed_documents
from app.rag.vector_store import create_schema, replace_document_chunks

logger = logging.getLogger(__name__)

# policy_documents.document_path is relative to the database folder.
DOCUMENTS_ROOT = Path(__file__).resolve().parents[2] / "database"

POLICY_DOCUMENTS_SQL = """
    SELECT policy_no, document_name, document_path
    FROM policy_documents
    ORDER BY policy_no, document_name
"""


def index_document(
    connection: psycopg.Connection, policy_no: str, document_name: str, path: Path
) -> int:
    chunks = chunk_policy_text(extract_text(path).text)
    embeddings = embed_documents([chunk.content for chunk in chunks])
    replace_document_chunks(connection, policy_no, document_name, chunks, embeddings)
    return len(chunks)


def index_all_policies() -> None:
    with get_connection() as connection:
        create_schema(connection)
        connection.commit()
        register_vector(connection)

        documents = connection.execute(POLICY_DOCUMENTS_SQL).fetchall()
        for document in documents:
            path = DOCUMENTS_ROOT / document["document_path"]
            try:
                count = index_document(
                    connection, document["policy_no"], document["document_name"], path
                )
            except DocumentReadError as error:
                logger.error("Skipped %s: %s", document["document_name"], error)
                continue
            connection.commit()
            logger.info("Indexed %s: %d chunks", document["document_name"], count)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    index_all_policies()
