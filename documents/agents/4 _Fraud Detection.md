Implement ONLY Agent 4: Fraud Detection Agent for ClaimGuard.

Goal:
Prepare the claim for the trained ML model and determine whether
additional investigation is required.

Input from shared state:
- customer
- policy
- claim_details
- extracted_documents

Internal flow:
Agent 4
  → deterministic feature engineering
  → trained ML model
  → prediction

Feature engineering MUST reproduce the exact features and
transformations used during ML training.

Output to shared state ONLY:
fraud_features
fraud_detection

fraud_detection should contain:
- status
- investigation_required
- probability
- model information

Important:
The model predicts investigation_required.
Do NOT claim that fraud definitely occurred.

Possible status:
- CLEAR
- INVESTIGATION_REQUIRED

Rules:
- Do not use an LLM for feature engineering.
- Do not modify the trained model.
- Do not decide policy coverage.
- Do not calculate claim payout.
- Do not approve/reject claims.
- Do not set global workflow status.

Load the existing trained model rather than retraining it.

Handle missing features, invalid values, model-loading errors and
prediction errors.

Use simple typed code and pytest.
Mock the model during unit tests.

Before coding, inspect the existing ML training code and model artifact.
Feature names must match training exactly.

Run tests and fix failures.

Stop after Agent 4.