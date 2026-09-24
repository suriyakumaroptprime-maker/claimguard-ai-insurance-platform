from app.agents.claim_calculation import calculate_payable
from app.agents.claim_evaluation import claim_evaluation_agent, find_deductible

POLICY = {"policy_no": "MOTOR-001", "insurance_type_code": "MOTOR", "sum_insured": "₹8 lakh"}
COVERAGE_CHUNK = {"chunk_id": 11, "section": "2. Coverage Rules",
                  "content": "Own damage from accidents is covered."}
DEDUCTIBLE_CHUNK = {"chunk_id": 12, "section": "2. Coverage Rules",
                    "content": "Cover for own damage.\nA compulsory deductible of ₹2,000 applies per claim."}


def claim_details(insurance_type: str = "MOTOR", **values: str) -> dict:
    return {
        "insurance_type": insurance_type,
        "fields": {name: {"value": value, "confidence": 0.9} for name, value in values.items()},
    }


def verification(status: str = "COVERED", coverage_limit: str | None = None,
                 evidence: list | None = None) -> dict:
    return {"status": status, "coverage_limit": coverage_limit,
            "evidence": [COVERAGE_CHUNK] if evidence is None else evidence}


def evaluate(details: dict, policy_verification: dict, policy: dict = POLICY) -> dict:
    state = {
        "policy": policy,
        "claim_details": details,
        "policy_verification": policy_verification,
        "fraud_detection": {"status": "CLEAR"},
        "extracted_documents": [],
    }
    result = claim_evaluation_agent(state)
    assert set(result) == {"claim_evaluation"}
    return result["claim_evaluation"]


def test_normal_claim() -> None:
    evaluation = evaluate(claim_details(repair_estimate_amount="₹45,000"), verification())

    assert evaluation == {
        "estimated_damage_amount": 45000.0,
        "covered_damage_amount": 45000.0,
        "deductions": [],
        "recommended_payable_amount": 45000.0,
        "coverage_limit": 800000.0,
        "evaluation_status": "CALCULATED",
    }


def test_documentary_estimate_preferred_over_claimed_amount() -> None:
    details = claim_details(claimed_amount="₹60,000", repair_estimate_amount="₹45,000")

    assert evaluate(details, verification())["estimated_damage_amount"] == 45000.0


def test_claimed_amount_used_when_no_estimate() -> None:
    details = claim_details("TRAVEL", claimed_amount="Rs. 18,500")

    assert evaluate(details, verification())["recommended_payable_amount"] == 18500.0


def test_health_uses_bill_amount() -> None:
    details = claim_details("HEALTH", bill_amount="₹1.2 lakh")

    assert evaluate(details, verification())["estimated_damage_amount"] == 120000.0


def test_deductible_stated_in_policy_evidence() -> None:
    evaluation = evaluate(
        claim_details(repair_estimate_amount="₹45,000"),
        verification(evidence=[COVERAGE_CHUNK, DEDUCTIBLE_CHUNK]),
    )

    assert evaluation["deductions"] == [{
        "type": "deductible",
        "amount": 2000.0,
        "source": "Policy chunk 12: A compulsory deductible of ₹2,000 applies per claim.",
    }]
    assert evaluation["covered_damage_amount"] == 45000.0
    assert evaluation["recommended_payable_amount"] == 43000.0


def test_deductible_without_stated_amount_is_not_invented() -> None:
    chunk = {"chunk_id": 13, "content": "Deductibles and sub-limits apply where specified."}
    evaluation = evaluate(claim_details(repair_estimate_amount="₹45,000"), verification(evidence=[chunk]))

    assert evaluation["deductions"] == []
    assert evaluation["recommended_payable_amount"] == 45000.0


def test_deductible_larger_than_damage_pays_zero() -> None:
    deductible = {"type": "deductible", "amount": 5000.0, "source": "chunk"}
    evaluation = calculate_payable(3000.0, 800000.0, deductible)

    assert evaluation["deductions"][0]["amount"] == 3000.0
    assert evaluation["recommended_payable_amount"] == 0.0


def test_non_covered_amount() -> None:
    evaluation = evaluate(
        claim_details(repair_estimate_amount="₹45,000"), verification(status="NOT_COVERED")
    )

    assert evaluation == {
        "estimated_damage_amount": 45000.0,
        "covered_damage_amount": 0.0,
        "deductions": [{
            "type": "non_covered",
            "amount": 45000.0,
            "source": "Policy verification status is NOT_COVERED.",
        }],
        "recommended_payable_amount": 0.0,
        "coverage_limit": 800000.0,
        "evaluation_status": "NOT_COVERED",
    }


def test_coverage_limit_caps_payable() -> None:
    evaluation = evaluate(claim_details(repair_estimate_amount="₹12 lakh"), verification())

    assert evaluation["recommended_payable_amount"] == 800000.0
    assert evaluation["deductions"] == [{
        "type": "above_coverage_limit",
        "amount": 400000.0,
        "source": "Payable amount capped at the coverage limit.",
    }]


def test_limit_stated_in_policy_evidence_takes_precedence() -> None:
    evaluation = evaluate(
        claim_details(repair_estimate_amount="₹45,000"), verification(coverage_limit="₹30,000")
    )

    assert evaluation["coverage_limit"] == 30000.0
    assert evaluation["recommended_payable_amount"] == 30000.0


def test_deductible_applied_before_limit() -> None:
    deductible = {"type": "deductible", "amount": 2000.0, "source": "chunk"}
    evaluation = calculate_payable(100000.0, 50000.0, deductible)

    assert [d["type"] for d in evaluation["deductions"]] == ["deductible", "above_coverage_limit"]
    assert evaluation["recommended_payable_amount"] == 50000.0


def test_missing_damage_amount() -> None:
    evaluation = evaluate(claim_details(incident_description="collision"), verification())

    assert evaluation["evaluation_status"] == "MISSING_DAMAGE_AMOUNT"
    assert evaluation["recommended_payable_amount"] is None
    assert evaluation["estimated_damage_amount"] is None


def test_invalid_damage_amount_is_missing() -> None:
    evaluation = evaluate(claim_details(repair_estimate_amount="not stated"), verification())

    assert evaluation["evaluation_status"] == "MISSING_DAMAGE_AMOUNT"


def test_missing_coverage_limit() -> None:
    evaluation = evaluate(
        claim_details(repair_estimate_amount="₹45,000"), verification(), policy={"policy_no": "X"}
    )

    assert evaluation["evaluation_status"] == "MISSING_COVERAGE_LIMIT"
    assert evaluation["estimated_damage_amount"] == 45000.0
    assert evaluation["recommended_payable_amount"] is None


def test_coverage_not_verified() -> None:
    evaluation = evaluate(
        claim_details(repair_estimate_amount="₹45,000"), verification(status="INSUFFICIENT_EVIDENCE")
    )

    assert evaluation["evaluation_status"] == "COVERAGE_NOT_VERIFIED"
    assert evaluation["recommended_payable_amount"] is None


def test_missing_policy_verification() -> None:
    result = claim_evaluation_agent({"claim_details": claim_details(repair_estimate_amount="₹45,000")})

    assert result["claim_evaluation"]["evaluation_status"] == "COVERAGE_NOT_VERIFIED"


def test_find_deductible_ignores_lines_without_currency_amount() -> None:
    chunk = {"chunk_id": 1, "content": "Section 2 deductible applies to 3 claims."}

    assert find_deductible({"evidence": [chunk]}) is None
