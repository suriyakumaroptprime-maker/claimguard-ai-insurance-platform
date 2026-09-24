Implement ONLY Agent 1: Ingestion Agent for ClaimGuard.

Goal:
Retrieve and validate customer + policy context from Render PostgreSQL.

Input:
- customer_id
- policy_no

Read from:
- customers
- policies
- customer_policies

Verify that policy_no belongs to customer_id.

Output to shared state ONLY:
- customer
- policy
- ingestion_status
- errors

Do NOT:
- process documents
- OCR/PDF extraction
- use LLM/RAG
- run ML/fraud detection
- make coverage decisions
- write retrieved data back to PostgreSQL

Requirements:
- Use existing project structure/dependencies.
- Load DATABASE_URL from .env.
- Use parameterized SQL.
- Do not expose secrets.
- Verify the actual database schema before writing queries.
- Handle missing customer, missing policy, ownership mismatch,
  invalid input, and DB errors.
- Keep code simple, typed, readable and testable.
- Use pytest with mocked DB access.
- Do not modify unrelated files.

Before coding:
inspect the existing project, state.py, database code and schema.

After coding:
run pytest, fix failures, run pytest again.

Stop after Agent 1.