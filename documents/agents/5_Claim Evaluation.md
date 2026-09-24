Implement ONLY Agent 5: Claim Evaluation Agent for ClaimGuard.

Goal:
Calculate the recommended payable claim amount using verified policy
coverage and claim evidence.

Input from shared state:
- policy
- claim_details
- policy_verification
- fraud_detection
- extracted_documents

Run only when the workflow router has allowed Agent 5 to execute.

Output to shared state ONLY:
claim_evaluation = {
    estimated_damage_amount,
    covered_damage_amount,
    deductions,
    recommended_payable_amount,
    coverage_limit,
    evaluation_status
}

Rules:
- Use policy coverage information.
- Use claim/document evidence.
- Apply deductibles and non-covered amounts when supported by policy.
- Never exceed the applicable coverage limit.
- Do not invent missing financial information.
- Do not approve/reject the claim.
- Do not perform fraud detection.
- Do not modify policy verification.

Keep calculation logic deterministic and testable.
Do not use an LLM for arithmetic.

Use pytest for:
- normal claim
- deductible
- non-covered amount
- coverage limit
- missing financial information

Keep code simple and readable.

Stop after Agent 5.