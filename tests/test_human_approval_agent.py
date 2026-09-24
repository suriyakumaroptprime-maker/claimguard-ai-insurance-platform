import copy
from datetime import date

import pytest

from app.agents.human_approval import (
    InvalidDecisionError,
    human_approval_agent,
    parse_amount_input,
    validate_decision,
)
from app.agents.human_review_summary import build_review_summary, format_review_summary

STATE = {
    "customer": {"customer_id": "CUS-M001", "full_name": "Test User", "email": "t@example.com",
                 "phone": "900000000", "city": "Chennai", "state": "Tamil Nadu"},
    "policy": {"policy_no": "MOTOR-001", "insurance_type_code": "MOTOR",
               "policy_name": "Motor Secure Comprehensive", "sum_insured": "₹8 lakh",
               "policy_status": "ACTIVE", "policy_start_date": date(2026, 1, 1),
               "policy_end_date": date(2026, 12, 31)},
    "claim_details": {
        "insurance_type": "MOTOR",
        "fields": {"repair_estimate_amount": {"value": "₹45,000", "confidence": 0.9,
                                              "source_file": "estimate.pdf",
                                              "evidence": "Total estimate Rs 45,000"}},
    },
    "policy_verification": {
        "status": "COVERED", "coverage_found": True, "coverage_type": "Own damage",
        "covered_items": ["Accidental damage"], "exclusions_triggered": [], "coverage_limit": None,
        "evidence": [{"chunk_id": 11, "policy_no": "MOTOR-001", "document_name": "MOTOR-001.pdf",
                      "section": "2. Coverage Rules", "content": "Own damage is covered.",
                      "similarity": 0.8}],
        "error": None,
    },
    "fraud_detection": {"status": "CLEAR", "investigation_required": False, "probability": 0.36,
                        "model": {"estimator": "LogisticRegression"}, "error": None},
    "claim_evaluation": {"estimated_damage_amount": 45000.0, "covered_damage_amount": 45000.0,
                         "deductions": [], "recommended_payable_amount": 45000.0,
                         "coverage_limit": 800000.0, "evaluation_status": "CALCULATED"},
}


def scripted_input(*answers: str):
    remaining = list(answers)
    prompts: list[str] = []

    def input_fn(prompt: str) -> str:
        prompts.append(prompt)
        return remaining.pop(0)

    return input_fn, prompts


def run(*answers: str, state: dict = STATE) -> tuple[dict, list[str]]:
    input_fn, _ = scripted_input(*answers)
    printed: list[str] = []
    result = human_approval_agent(state, input_fn=input_fn, print_fn=printed.append)
    return result, printed


# ------------------------------------------------------------------
# Decision options
# ------------------------------------------------------------------

def test_approved() -> None:
    result, _ = run("APPROVED", "45,000", "Priya (claims)", "Documents verified")

    assert result == {"human_approval": {
        "decision": "APPROVED",
        "approved_amount": 45000.0,
        "reviewer": "Priya (claims)",
        "comments": "Documents verified",
    }}


def test_approved_with_lower_amount() -> None:
    result, _ = run("approved", "30000", "Priya", "")

    assert result["human_approval"]["decision"] == "APPROVED"
    assert result["human_approval"]["approved_amount"] == 30000.0


def test_rejected() -> None:
    result, _ = run("REJECTED", "", "Priya", "Damage predates policy start")

    assert result["human_approval"] == {
        "decision": "REJECTED",
        "approved_amount": None,
        "reviewer": "Priya",
        "comments": "Damage predates policy start",
    }


def test_request_more_information() -> None:
    result, _ = run("REQUEST_MORE_INFORMATION", "", "Priya", "Need the FIR copy")

    assert result["human_approval"]["decision"] == "REQUEST_MORE_INFORMATION"
    assert result["human_approval"]["approved_amount"] is None


# ------------------------------------------------------------------
# Invalid input
# ------------------------------------------------------------------

@pytest.mark.parametrize(
    ("decision", "amount", "reviewer", "comments", "recommended", "message"),
    [
        ("MAYBE", None, "Priya", "", 45000.0, "Decision must be one of"),
        ("APPROVED", 45000.0, "  ", "", 45000.0, "Reviewer name is required"),
        ("APPROVED", None, "Priya", "", 45000.0, "approved_amount is required"),
        ("APPROVED", 0.0, "Priya", "", 45000.0, "must be greater than 0"),
        ("APPROVED", -10.0, "Priya", "", 45000.0, "must be greater than 0"),
        ("APPROVED", 50000.0, "Priya", "", 45000.0, "exceeds the evaluated payable amount"),
        ("APPROVED", 1000.0, "Priya", "", None, "no evaluated payable amount"),
        ("REJECTED", 1000.0, "Priya", "reason", 45000.0, "must be empty"),
        ("REJECTED", None, "Priya", " ", 45000.0, "Comments are required"),
        ("REQUEST_MORE_INFORMATION", None, "Priya", "", 45000.0, "Comments are required"),
    ],
)
def test_invalid_decisions(decision, amount, reviewer, comments, recommended, message) -> None:
    with pytest.raises(InvalidDecisionError, match=message):
        validate_decision(decision, amount, reviewer, comments, recommended)


def test_non_numeric_amount() -> None:
    with pytest.raises(InvalidDecisionError, match="not a number"):
        parse_amount_input("forty")
    assert parse_amount_input(" ") is None
    assert parse_amount_input("1,250.50") == 1250.5


def test_invalid_input_is_asked_again() -> None:
    result, printed = run(
        "APPROVED", "99,999", "Priya", "",       # exceeds evaluated amount
        "APPROVED", "abc", "Priya", "",          # not a number
        "APPROVED", "45000", "Priya", "Verified",
    )

    assert result["human_approval"]["approved_amount"] == 45000.0
    errors = [line for line in printed if line.startswith("Invalid input")]
    assert len(errors) == 2
    assert "exceeds the evaluated payable amount" in errors[0]
    assert "not a number" in errors[1]


def test_cannot_approve_without_evaluated_amount() -> None:
    state = STATE | {"claim_evaluation": {"evaluation_status": "COVERAGE_NOT_VERIFIED",
                                          "recommended_payable_amount": None}}
    result, printed = run(
        "APPROVED", "1000", "Priya", "",
        "REQUEST_MORE_INFORMATION", "", "Priya", "Coverage could not be verified",
        state=state,
    )

    assert result["human_approval"]["decision"] == "REQUEST_MORE_INFORMATION"
    assert any("no evaluated payable amount" in line for line in printed)


# ------------------------------------------------------------------
# Review display and state safety
# ------------------------------------------------------------------

def test_reviewer_sees_full_assessment() -> None:
    _, printed = run("REQUEST_MORE_INFORMATION", "", "Priya", "Need photos")
    text = printed[0]

    for expected in (
        "CUS-M001", "Test User",                              # customer
        "MOTOR-001", "Motor Secure Comprehensive",           # policy
        "repair_estimate_amount: ₹45,000", "estimate.pdf",    # claim + source
        "Own damage",                                         # coverage result
        "screening signal, not a fraud finding", "0.36",      # investigation result
        "recommended_payable_amount: 45000.0",                # payable amount
        "[chunk 11] MOTOR-001.pdf - 2. Coverage Rules",       # supporting evidence
    ):
        assert expected in text


def test_summary_handles_missing_sections() -> None:
    summary = build_review_summary({})

    assert summary["evaluation"]["recommended_payable_amount"] is None
    assert "(none)" in format_review_summary(summary)


def test_only_human_approval_is_output_and_state_is_unchanged() -> None:
    state = copy.deepcopy(STATE)
    result, _ = run("APPROVED", "45000", "Priya", "", state=state)

    assert set(result) == {"human_approval"}
    assert state == STATE
