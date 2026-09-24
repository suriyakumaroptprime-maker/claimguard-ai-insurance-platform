Implement ONLY Agent 6: Human Approval component for ClaimGuard.

Goal:
Present the completed claim assessment to a human reviewer and capture
the final human decision.

Input from shared state:
- customer
- policy
- claim_details
- policy_verification
- fraud_detection
- claim_evaluation

Display enough information for the reviewer to understand:
- customer
- policy
- claim
- coverage result
- investigation result
- recommended payable amount
- supporting evidence

Human decision options:
- APPROVED
- REJECTED
- REQUEST_MORE_INFORMATION

Output to shared state ONLY:
human_approval = {
    decision,
    approved_amount,
    reviewer,
    comments
}

Rules:
- The human makes the final decision.
- Do not automatically approve/reject.
- Do not change ML prediction.
- Do not change policy verification.
- Do not recalculate claim evaluation.
- Validate approved_amount against the evaluated amount.
- Keep the component simple and auditable.

Add pytest tests for each decision option and invalid input.

Stop after Agent 6.