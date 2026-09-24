# ClaimGuard observability

Three layers, each with one job. All are optional: the app processes claims
normally with every layer disabled, and a failure in any layer never stops a claim.

| Layer | Job | Where to look |
|---|---|---|
| **LangSmith** | Agent + LLM observability | LangSmith project: one trace per claim, one thread per claim |
| **Prometheus** | API, workflow, agent and ML operational metrics | `GET /metrics`, Grafana dashboard |
| **Ragas** | Offline RAG quality of Agent 3 | `app/rag/evaluation/results/`, and as feedback on the claim's LangSmith trace |

## LangSmith

Set in `.env`: `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, and optionally
`LANGSMITH_ENDPOINT` and `LANGSMITH_PROJECT`.

Each claim is one trace whose root run id **is the claim id** (`claim_workflow`), with:

- one run per agent: `agent_1_ingestion` … `agent_5_claim_evaluation`, with
  latency, status and a summary of the output (statuses, counts, amounts);
- `llm_DocumentExtraction` / `llm_CoverageAssessment` LLM runs with model
  (`ls_model_name`), provider, input/output/total tokens, finish reason, SDK
  retries and, if configured, cost;
- `agent_6_human_approval` when the reviewer decides: its own trace in the same
  LangSmith **thread** (`thread_id` = claim id). Reviewer name and comments are
  not recorded.

Run metadata: `claim_id`, `workflow_id`, `thread_id`, `policy_no`,
`insurance_type`, `agent_name`, `agent_status`, `workflow_status`.

**Personal data:** with `LANGSMITH_TRACING=true`, LangGraph would normally
auto-trace every graph run with the full claim state (document text, names,
diagnoses). The app turns that auto-tracing off around graph execution and sends
only the runs above. Prompt and document content is sent only when
`LANGSMITH_CAPTURE_CONTENT=true`. Credentials, tokens and database URLs are never sent.

Cost: set `LLM_INPUT_COST_PER_MILLION_TOKENS` and `LLM_OUTPUT_COST_PER_MILLION_TOKENS`
for the Groq model; they are sent as `input_cost` / `output_cost` / `total_cost`.

## Prometheus

`GET /metrics` on the API (disable with `PROMETHEUS_ENABLED=false`). Restrict
access to it at the network level in production.

| Area | Metrics |
|---|---|
| Requests | `claimguard_http_requests_total{method,route,status}`, `claimguard_http_request_duration_seconds`, `claimguard_http_request_errors_total` |
| Workflow | `claimguard_claims_processed_total`, `claimguard_claims_completed_total`, `claimguard_claims_stopped_total{reason}`, `claimguard_workflow_failures_total`, `claimguard_workflow_duration_seconds{outcome}` |
| Agents | `claimguard_agent_executions_total{agent,status}`, `claimguard_agent_duration_seconds{agent}`, `claimguard_agent_failures_total{agent,reason}`, `claimguard_human_decisions_total{decision}` |
| ML model | `claimguard_ml_predictions_total{outcome=CLEAR\|INVESTIGATION_REQUIRED}`, `claimguard_ml_investigation_required_total{source=model\|fallback}`, `claimguard_ml_screenings_without_prediction_total{reason}`, `claimguard_ml_prediction_duration_seconds`, `claimguard_ml_model_errors_total{stage}` |
| ML offline | `claimguard_ml_offline_evaluation{model,metric,dataset}` |

**ML accuracy:** production predictions have no ground-truth labels, so no live
accuracy, precision, recall or F1 is calculated. `claimguard_ml_offline_evaluation`
exposes the deployed model's results on its 20% training hold-out split
(`app/ml/artifacts/model_comparison.csv`), labelled as such. It describes the synthetic
training data, not production performance.

### Dashboard

```
docker compose -f monitoring/docker-compose.yml up -d
```

Prometheus: http://localhost:9090. Grafana: http://localhost:3001 (first login
admin/admin), dashboard **ClaimGuard - operations**.

## Ragas (Agent 3 RAG evaluation)

Runs separately from claim processing and never during a claim.

```
uv run python -m app.rag.evaluation.build_dataset --limit 20
uv run python -m app.rag.evaluation.run_ragas --push-langsmith
```

`build_dataset` reads finished claims (read-only) and, for each, uses Agent 3's
own query builder, the production pgvector retriever and Agent 3's saved answer.
Each JSONL sample has `question`, `claim_details`, `retrieved_context`,
`generated_answer` and optional `reference_answer`.

| Metric | Needs | Without a reference answer |
|---|---|---|
| faithfulness | question, answer, context | computed |
| answer_relevancy | question, answer (+ BGE embeddings) | computed |
| context_precision | question, context + reference or answer | computed with the reference-free variant |
| context_recall | question, context, reference | **skipped** (reported as skipped) |

To enable context recall and reference-based precision, add human-written
answers to `app/rag/evaluation/datasets/references.jsonl`:

```
{"claim_id": "<claim uuid>", "reference_answer": "COVERED under hospitalisation; no exclusions apply."}
```

The judge is the existing Groq model (`GROQ_MODEL`); embeddings use the existing
`BAAI/bge-small-en-v1.5`. Results: `app/rag/evaluation/results/latest.json`
and timestamped JSON/CSV files. A failing metric is recorded as an error for that
sample and does not stop the run.

With `--push-langsmith`, each score is also attached as feedback
(`ragas_faithfulness`, …) on the claim's `claim_workflow` run in LangSmith.
