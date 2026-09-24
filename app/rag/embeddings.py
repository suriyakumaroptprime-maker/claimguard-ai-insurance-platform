"""Embeddings with BAAI/bge-small-en-v1.5."""

from functools import cache

import numpy as np
from sentence_transformers import SentenceTransformer

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIMENSION = 384
# BGE v1.5 recommends this instruction for retrieval queries (not for passages).
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


@cache
def get_model() -> SentenceTransformer:
    return SentenceTransformer(EMBEDDING_MODEL)


def embed_documents(texts: list[str]) -> np.ndarray:
    return get_model().encode(texts, normalize_embeddings=True)


def embed_query(text: str) -> np.ndarray:
    return get_model().encode(QUERY_INSTRUCTION + text, normalize_embeddings=True)
