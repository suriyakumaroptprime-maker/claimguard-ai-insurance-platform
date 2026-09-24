# ClaimGuard Synthetic Insurance Dataset

This package contains development/demo data for the ClaimGuard architecture.

## Contents
- `claimguard_seed.sql` — PostgreSQL schema + seed data
- `customers.csv` — 20 synthetic customers (5 per insurance type)
- `policies.csv` — 20 synthetic policies (5 per insurance type)
- `policy_documents/` — 20 policy PDFs, named exactly by policy number

## Distribution
- Home: 5 policies + 5 customers
- Motor: 5 policies + 5 customers
- Travel: 5 policies + 5 customers
- Health: 5 policies + 5 customers

## RAG ingestion
The PDFs are intentionally structured around:
1. Eligibility
2. Coverage rules
3. Claim process
4. Required documents
5. Exclusions / conditions

A RAG ingestion pipeline can use the filename/policy number as metadata:
`policy_no`, `insurance_type`, `document_type`, `version`.

## Important
All people, policy names, premiums, limits and wording are synthetic. They are for ClaimGuard development/testing and are not real insurance products or contracts.
