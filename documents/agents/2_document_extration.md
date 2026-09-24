Implement ONLY Agent 2: Document Understanding Agent for ClaimGuard.

Goal:
Understand submitted claim documents and extract factual claim information.

Input from shared state:
- customer
- policy
- documents

Processing:
PDF/image → text extraction → OCR fallback → LLM semantic extraction.

The system must handle:
- normal PDFs
- scanned PDFs
- images
- OCR spelling mistakes
- different document layouts
- different field names

Use LLM structured output/Pydantic. Do not rely on regex as the
main understanding mechanism.

Output to shared state ONLY:
1. extracted_documents
   - file_name
   - document_type
   - extraction_method
   - raw_text
   - extracted fields
   - evidence
   - confidence

2. claim_details
   - canonical structured claim information

Rules:
- Never invent values.
- Preserve original OCR/raw text.
- Semantic interpretation may correct obvious OCR mistakes.
- Preserve evidence for extracted values.
- Handle MOTOR, HOME, TRAVEL and HEALTH.
- Do NOT decide coverage, fraud, claim amount, approval or rejection.
- Do NOT create RAG embeddings.
- Do NOT query PostgreSQL unnecessarily.
- Do NOT add extra outputs.

Handle missing/corrupt/unsupported documents, OCR failure and LLM failure.

Use simple, typed, readable code and pytest.
Mock LLM calls in unit tests.

Before coding, inspect existing Agent 1 state and dependencies.

After coding, run pytest, fix failures, run pytest again.

Stop after Agent 2.