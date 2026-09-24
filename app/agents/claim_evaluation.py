"""Agent 5: Claim Evaluation Agent.

Calculates the recommended payable amount from verified policy coverage and
claim evidence, using deterministic arithmetic only. Does not approve/reject
the claim, detect fraud, or change policy verification.
"""

import re
from typing import Any

from app.agents.claim_calculation import calculate_payable, not_calculated, not_covered
from app.ml.feature_engineering import parse_amount
from app.workflow.state import ClaimDetails, ClaimState, Deduction, PolicyVerification

# Documentary evidence of the loss first, then the amount the customer claimed.
DAMAGE_AMOUNT_FIELDS: dict[str, tuple[str, ...]] = {
    "MOTOR": ("repair_estimate_amount", "claimed_amount"),
    "HOME": ("repair_estimate_amount", "claimed_amount"),
    "HEALTH": ("bill_amount", "claimed_amount"),
    "TRAVEL": ("claimed_amount",),
}

# A deductible is applied only when the policy wording states an amount.
CURRENCY_AMOUNT = re.compile(
    r"(?:₹|rs\.?|inr)\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:lakh|lac|crore))?", re.IGNORECASE
)


def claim_evaluation_agent(state: ClaimState) -> ClaimState:
    """Return claim_evaluation for the shared state."""
    verification = state.get("policy_verification") or {}
    estimated_damage = find_damage_amount(state.get("claim_details"))
    coverage_limit = find_coverage_limit(verification, state.get("policy"))

    status = verification.get("status")
    if status == "NOT_COVERED":
        evaluation = not_covered(estimated_damage, coverage_limit)
    elif status != "COVERED":
        evaluation = not_calculated("COVERAGE_NOT_VERIFIED", estimated_damage, coverage_limit)
    elif estimated_damage is None:
        evaluation = not_calculated("MISSING_DAMAGE_AMOUNT", None, coverage_limit)
    elif coverage_limit is None:
        evaluation = not_calculated("MISSING_COVERAGE_LIMIT", estimated_damage, None)
    else:
        evaluation = calculate_payable(estimated_damage, coverage_limit, find_deductible(verification))
    return {"claim_evaluation": evaluation}


def positive_amount(value: Any) -> float | None:
    amount = parse_amount(value)
    return amount if amount is not None and amount > 0 else None


def find_damage_amount(claim_details: ClaimDetails | None) -> float | None:
    claim_details = claim_details or {}
    fields = claim_details.get("fields") or {}
    for name in DAMAGE_AMOUNT_FIELDS.get(claim_details.get("insurance_type"), ("claimed_amount",)):
        amount = positive_amount(fields.get(name, {}).get("value"))
        if amount is not None:
            return amount
    return None


def find_coverage_limit(
    verification: PolicyVerification | dict, policy: dict[str, Any] | None
) -> float | None:
    """Limit stated in the retrieved policy evidence, else the policy's sum insured."""
    stated_limit = positive_amount(verification.get("coverage_limit"))
    if stated_limit is not None:
        return stated_limit
    return positive_amount((policy or {}).get("sum_insured"))


def find_deductible(verification: PolicyVerification | dict) -> Deduction | None:
    for chunk in verification.get("evidence") or []:
        for line in chunk.get("content", "").splitlines():
            if "deductible" not in line.lower():
                continue
            match = CURRENCY_AMOUNT.search(line)
            amount = positive_amount(match.group()) if match else None
            if amount is not None:
                return {
                    "type": "deductible",
                    "amount": amount,
                    "source": f"Policy chunk {chunk.get('chunk_id')}: {line.strip()}",
                }
    return None
