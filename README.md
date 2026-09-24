# ClaimGuard

AI-assisted insurance claim processing: a six-agent LangGraph workflow (FastAPI backend)
with a Next.js frontend. PostgreSQL with pgvector runs externally on Render.

## Run with Docker

```
cp .env.example .env        # then fill in the values
docker compose up --build
```

- Frontend: http://localhost:3000
- API: http://localhost:8000 (`/health`, `/metrics`, `/docs`)

`.env` is read at runtime by Docker Compose and is never copied into an image.
Values in `.env` must not be wrapped in quotes when used with plain `docker run --env-file`.

| Service | Image | Notes |
|---|---|---|
| backend | `Dockerfile` (Python 3.11, uv) | Agents, RAG retrieval (pgvector + BAAI/bge-small-en-v1.5, bundled in the image), ML model, LangSmith tracing, Prometheus `/metrics`. Uploaded claim documents are kept in the `uploads` volume. |
| frontend | `frontend/Dockerfile` (Node 24, Next.js standalone) | `NEXT_PUBLIC_API_URL` is a build argument: the URL the browser uses for the API. |

Other commands:

```
docker compose logs -f backend
docker compose down                      # stop (keeps the uploads volume)
docker compose run --rm backend python -m app.rag.evaluation.build_dataset
docker compose run --rm backend python -m app.rag.evaluation.run_ragas --push-langsmith
```

Optional Prometheus + Grafana: see `monitoring/README.md`.

## Run without Docker

```
uv sync
uv run uvicorn app.main:app --reload          # backend
cd frontend && npm install && npm run dev           # frontend (needs frontend/.env.local)
uv run pytest
```
