"""Deterministic payable-amount calculation for a covered claim."""

from app.workflow.state import ClaimEvaluation, Deduction


def calculate_payable(
    estimated_damage: float,
    coverage_limit: float,
    deductible: Deduction | None = None,
) -> ClaimEvaluation:
    """covered damage -> minus deductible -> capped at the coverage limit."""
    covered_damage = round(estimated_damage, 2)
    deductions: list[Deduction] = []

    payable = covered_damage
    if deductible is not None:
        applied = round(min(deductible["amount"], payable), 2)
        deductions.append({**deductible, "amount": applied})
        payable = round(payable - applied, 2)

    if payable > coverage_limit:
        deductions.append({
            "type": "above_coverage_limit",
            "amount": round(payable - coverage_limit, 2),
            "source": "Payable amount capped at the coverage limit.",
        })
        payable = round(coverage_limit, 2)

    return {
        "estimated_damage_amount": covered_damage,
        "covered_damage_amount": covered_damage,
        "deductions": deductions,
        "recommended_payable_amount": payable,
        "coverage_limit": round(coverage_limit, 2),
        "evaluation_status": "CALCULATED",
    }


def not_covered(estimated_damage: float | None, coverage_limit: float | None) -> ClaimEvaluation:
    deductions: list[Deduction] = []
    if estimated_damage is not None:
        deductions.append({
            "type": "non_covered",
            "amount": round(estimated_damage, 2),
            "source": "Policy verification status is NOT_COVERED.",
        })
    return {
        "estimated_damage_amount": estimated_damage,
        "covered_damage_amount": 0.0,
        "deductions": deductions,
        "recommended_payable_amount": 0.0,
        "coverage_limit": coverage_limit,
        "evaluation_status": "NOT_COVERED",
    }


def not_calculated(
    status: str, estimated_damage: float | None, coverage_limit: float | None
) -> ClaimEvaluation:
    return {
        "estimated_damage_amount": estimated_damage,
        "covered_damage_amount": None,
        "deductions": [],
        "recommended_payable_amount": None,
        "coverage_limit": coverage_limit,
        "evaluation_status": status,
    }
