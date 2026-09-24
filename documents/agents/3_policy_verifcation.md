Agent 3 — Policy Verification / RAG

Implement ONLY Agent 3: Policy Verification Agent for ClaimGuard.

Goal:
Use RAG to verify whether the submitted claim is supported by the
customer's policy document.

Input from shared state:
- customer
- policy
- claim_details
- extracted_documents

RAG stack:
- Embedding model: BAAI/bge-small-en-v1.5
- Vector database: PostgreSQL + pgvector
- PostgreSQL: Render PostgreSQL
- LLM: use the existing project LLM/configuration
- Do NOT introduce ChromaDB, Qdrant, Pinecone, FAISS, or another
  vector database.

RAG flow:

Policy document
    ↓
text/chunks
    ↓
BAAI/bge-small-en-v1.5
    ↓
embeddings
    ↓
Render PostgreSQL + pgvector
    ↓
similarity retrieval
    ↓
relevant policy chunks
    ↓
LLM
    ↓
policy verification

Use the existing RAG pipeline if one already exists.
Do not create a second RAG implementation.

Retrieve policy evidence relevant to the claim_details.

Output to shared state ONLY:

policy_verification = {
    "status": "COVERED | NOT_COVERED | INSUFFICIENT_EVIDENCE",
    "coverage_found": ...,
    "coverage_type": ...,
    "covered_items": [...],
    "exclusions_triggered": [...],
    "coverage_limit": ...,
    "evidence": [...]
}

Rules:
- Base the result only on retrieved policy evidence.
- Preserve the policy chunk/document evidence used for the decision.
- Do not invent coverage.
- Do not perform fraud detection.
- Do not calculate final claim payout.
- Do not approve/reject the claim.
- Do not modify Agent 4 results.
- Do not set global workflow_status; the router handles that.
- Do not create another vector database.
- Do not change the embedding model.

Before coding:
inspect the existing RAG pipeline, pgvector schema, embedding configuration,
and database connection code.

If policy documents have not yet been embedded into pgvector, do NOT silently
create a separate indexing system inside Agent 3. Identify the existing
ingestion/indexing path or report the missing dependency.

Keep the implementation simple, typed, readable and testable.

Tests:
- mock vector retrieval
- mock LLM response
- test COVERED
- test NOT_COVERED
- test INSUFFICIENT_EVIDENCE
- test empty retrieval
- test database/vector retrieval failure



Stop after Agent 3.