# ClaimGuard

ClaimGuard is an AI-assisted insurance claims application for **health, motor, travel and home insurance**. A policyholder submits supporting documents. The system checks the policy, flags claims that may need investigation and calculates a suggested payout. A human reviewer makes the final decision.

![ClaimGuard home dashboard](sample/claimguard-home-dashboard.png)

## What I built

I built the claim processing workflow, the FastAPI backend and a Next.js interface. The project connects three pieces of evidence that a reviewer needs to check together — what the customer submitted, what the policy covers and how the suggested payment was calculated.

- **Policyholder portal** — Customers can sign in, view their profile and policies, upload documents, follow a claim’s progress and access its report.
- **Review workflow** — Reviewers can inspect the evaluation and record a decision, an approved amount where applicable and comments through the API.
- **Admin dashboards** — Administrators can inspect runtime metrics, agent traces and offline retrieval evaluation results.
- **Demo environment** — I used 20 synthetic customers, 20 policies and 20 policy PDFs, with five examples in each insurance category. The investigation model uses a separate dataset of 100,000 synthetic claims.

## How a claim moves through the system

LangGraph coordinates five automated stages. The sixth stage runs through the decision API after the automated workflow stops.

```mermaid
flowchart TD
    A[Submit claim] --> B{Customer and policy verified?}
    B -->|No| C[Ingestion failed]
    B -->|Yes| D[Extract document evidence]
    D --> E[Check policy coverage]
    D --> F[Score investigation risk]
    E --> G[Evaluate claim and calculate payout]
    F --> G
    G --> H[Await human review]
    H --> I[Approve]
    H --> J[Reject]
    H --> K[Request more information]
```

| Stage | Implementation |
| --- | --- |
| 1. Ingestion | Verify the customer and policy association in PostgreSQL. Stop if verification fails. |
| 2. Document understanding | Read embedded PDF text and use RapidOCR for scans or images. Use a Groq-hosted language model to extract structured claim details. |
| 3. Policy verification | Retrieve relevant passages from the matching policy and assess coverage as `COVERED`, `NOT_COVERED` or `INSUFFICIENT_EVIDENCE`. |
| 4. Investigation screening | Build model features and flag claims with an investigation probability of at least 0.50. A flag calls for review and does not establish fraud. |
| 5. Claim evaluation | Wait for both parallel checks. Where evidence permits, exclude uncovered costs, subtract the applicable deductible and cap payment at the coverage limit. |
| 6. Human decision | Accept `APPROVED`, `REJECTED` or `REQUEST_MORE_INFORMATION`. Approval requires a positive amount no greater than the evaluated payable amount. |

**Example calculation** — For ₹80,000 in estimated damage, ₹10,000 in uncovered costs and a ₹5,000 deductible, the remaining covered amount is ₹65,000. A ₹60,000 coverage limit brings the recommendation to **₹60,000**. This example illustrates the calculation and is independent of the sample claim below.

## Architecture

| Component | Technology and responsibility |
| --- | --- |
| Web application | Next.js and TypeScript for the public dashboard, login and portal |
| API and persistence | FastAPI, JWT session cookies, Psycopg and PostgreSQL for accounts, workflow state and decisions |
| Orchestration | LangGraph routes claims, runs coverage and investigation checks in parallel and saves progress through the application service |
| Policy search | Policy PDFs are split into passages, embedded with `BAAI/bge-small-en-v1.5` and indexed in PostgreSQL with pgvector |
| Machine learning | Python, pandas, scikit-learn, XGBoost and LightGBM for feature preparation and model comparison |
| Evaluation and monitoring | RAGAS for offline evaluation, LangSmith for tracing, Prometheus for metrics and Grafana for visualization |
| Deployment | Docker Compose runs the frontend and backend. PostgreSQL runs separately. A named volume retains uploads across restarts. |

## Evaluation results

These figures come from saved project artifacts. They describe development experiments on limited data and do not establish performance on live insurance claims.

### Investigation screening

I compared four classifiers using an 80/20 training and test split. The target was `investigation_required`. The training script selects the model with the highest area under the precision–recall curve (PR-AUC).

| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Logistic regression** | **72.19%** | 65.48% | 45.98% | 0.5402 | 0.7634 | **0.6434** |
| Random forest | 71.56% | 64.36% | 44.74% | 0.5278 | 0.7495 | 0.6178 |
| XGBoost | 72.06% | 64.94% | 46.48% | 0.5418 | 0.7595 | 0.6348 |
| LightGBM | 72.03% | 64.91% | 46.33% | 0.5407 | 0.7606 | 0.6376 |

Logistic regression led on PR-AUC, while XGBoost had the highest F1. At the evaluated threshold, logistic regression identified about **46 of every 100** positive cases. That leaves more than half unflagged, so a clear score should never bypass human review.

See the [model comparison](app/ml/artifacts/model_comparison.csv) and [training code](app/ml/training/ml_models.py).

### Policy retrieval and answer quality

The saved RAGAS run evaluated **four samples**. Mean context precision was **1.0000**, answer relevancy was **0.6736** and faithfulness was **0.2333**. Context recall was skipped for all four samples and remains unknown.

The strongest finding is the gap between retrieval and answer quality. The evaluator rated the retrieved context highly, yet many generated statements lacked support in that context. The next step is to test more policies, add reference answers for recall and require supporting passages for each coverage conclusion.

## Run locally

Use a fresh development database and synthetic documents. The setup below assumes Python 3.11, [uv](https://docs.astral.sh/uv/), Docker Compose, a Groq API key and a PostgreSQL server with pgvector available. Run commands from the repository root.

### 1. Configure the environment

```sh
cp .env.example .env
uv sync
uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
```

On PowerShell, use `Copy-Item .env.example .env` for the first command. Save the generated secret in the local environment file.

| Variable | Local configuration |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection URL accessible from both the host and backend container |
| `GROQ_API_KEY` | API key for document extraction and policy verification |
| `JWT_SECRET` | Generated session signing secret |
| `FRONTEND_ORIGINS` | `http://localhost:3000` |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` at frontend build time |
| `COOKIE_SECURE` | `false` for local HTTP, `true` for HTTPS |
| `LANGSMITH_CAPTURE_CONTENT` | Keep `false` to avoid including document contents in traces |

### 2. Prepare PostgreSQL

The archived [seed file](database/claimguard_seed.sql) contains JSON-style double-quoted values in its INSERT statements. PostgreSQL interprets those as identifiers. For this version, save the following as `seed_demo.py` in the project root. It converts those values in memory, including escaped rupee symbols, and leaves the original file unchanged.

```python
import json
import re
from pathlib import Path

import psycopg
from psycopg import sql
from app.services.database import get_database_url

seed = Path("database/claimguard_seed.sql").read_text(encoding="utf-8")
with psycopg.connect(get_database_url(), autocommit=True) as conn:
    def literal(match):
        return sql.Literal(json.loads(match.group())).as_string(conn)

    statements = [
        re.sub(r'"(?:[^"\\]|\\.)*"', literal, line)
        if line.startswith("INSERT INTO ") else line
        for line in seed.splitlines()
    ]
    conn.execute("\n".join(statements))
```

```sh
uv run python seed_demo.py
uv run python -m database.create_user_accounts
uv run python -m app.rag.index_policies
```

The account script exports newly created credentials to `database/user_credentials.csv`. Keep this file private. The indexer needs permission to create the vector extension or an existing installation in the database. Check its logs for skipped PDFs.

### 3. Start the application

```sh
docker compose up --build
```

Open the [web app](http://localhost:3000), [API documentation](http://localhost:8000/docs) or [health endpoint](http://localhost:8000/health). Use `docker compose logs -f backend` to follow processing and `docker compose down` to stop the services.

For development without Docker, run `uv run uvicorn app.main:app --reload` in one terminal. In another, enter `frontend/`, set `NEXT_PUBLIC_API_URL=http://localhost:8000` in `.env.local`, then run `npm install` and `npm run dev`.

## Walk through a sample claim

1. Sign in with the generated policyholder account for synthetic customer `CUS-HL004`.
2. Select policy `HEALTH-004` and upload the claim form, discharge summary and hospital bill from [the sample claim folder](database/claim_documents/manoj_kumar/).
3. Track the claim in the portal. When it reaches `AWAITING_HUMAN_REVIEW`, use the claim ID in the interactive API docs to retrieve the review.
4. Inspect the coverage evidence, investigation flag and payout calculation. Submit a decision with the reviewer’s name and comments. Include an approved amount only for an approval.
5. Return to the policyholder portal to inspect the updated status and available report.

### Key API routes

| Method and route | Purpose |
| --- | --- |
| `POST /auth/login` | Start a session |
| `POST /me/claims` | Submit a policyholder claim for background processing |
| `GET /me/claims/{claim_id}` | Read progress for the signed-in customer’s claim |
| `GET /me/claims/{claim_id}/report` | Retrieve the customer report |
| `GET /claims/{claim_id}/review` | Inspect the reviewer summary |
| `POST /claims/{claim_id}/decision` | Record a human decision |
| `GET /metrics` | Read Prometheus metrics when enabled |

## Testing and monitoring

Run `uv run pytest` to execute the backend tests. The [test suite](tests/) covers routing, OCR, structured extraction, policy retrieval, feature engineering, payment calculations, decision validation, authentication, reports and monitoring.

To evaluate policy verification against completed demo runs, use the following commands with the evaluation provider settings configured.

```sh
uv run python -m app.rag.evaluation.build_dataset
uv run python -m app.rag.evaluation.run_ragas
```

See the [monitoring guide](monitoring/README.md) for Prometheus and Grafana setup. LangSmith tracing is optional.

## Repository guide

| Directory | Contents |
| --- | --- |
| [app/agents](app/agents/) | Claim processing and decision logic |
| [app/workflow](app/workflow/) | Graph, shared state and progress tracking |
| [app/api](app/api/) and [app/services](app/services/) | API routers, database access, document processing and reports |
| [app/rag](app/rag/) | Policy indexing, retrieval and evaluation |
| [app/ml](app/ml/) | Training data, feature engineering, model artifacts and inference |
| [frontend](frontend/) | Next.js application |
| [database](database/) | Demo schema, account setup and synthetic documents |
| [app/observability](app/observability/) | Tracing, metrics and dashboard data |

## Before public deployment

- Enforce reviewer authentication and role checks on the claim review and decision routes. The current handlers accept a reviewer name in the request and lack an explicit reviewer authorization dependency.
- Keep secrets, generated credentials, uploads and claim-derived evaluation files out of Git. Inspect saved evaluation results for personal data before publishing.
- Use synthetic documents for demonstrations. The extraction and verification stages can send claim information to an external model provider.
- Validate the investigation threshold and coverage assessments on a larger, independently reviewed dataset before using them in operational decisions.
