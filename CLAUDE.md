# ClaimGuard - Claude Development Instructions

## Project Goal

ClaimGuard is an AI-powered insurance claim processing system.

The application handles:

- Home Insurance
- Motor Insurance
- Travel Insurance
- Health Insurance

The system will eventually include:

- PostgreSQL
- FastAPI
- LangGraph agents
- RAG
- Vector database
- ML models
- LLM integration
- Claim processing
- Policy verification
- Document analysis

---

# Development Rules

## 1. Code Quality

Write production-quality Python.

Requirements:

- Clean
- Readable
- Modular
- Type hinted
- Small functions
- Clear naming
- Proper error handling
- No unnecessary abstraction
- No duplicated logic
- No hardcoded credentials

Do NOT generate unnecessarily complex code.

Prefer simple solutions that are easy to maintain.

---

# 2. Environment Variables

All secrets must come from `.env`.

Never hardcode:

- Database passwords
- API keys
- JWT secrets
- LLM API keys
- Database URLs

Example:

```env
DATABASE_URL=postgresql://...