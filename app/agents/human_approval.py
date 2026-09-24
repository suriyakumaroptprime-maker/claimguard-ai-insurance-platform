"""Agent 6: Human Approval.

Shows the completed claim assessment to a human reviewer and records their
decision. The reviewer makes the final decision; this component only validates
and records it. It does not change the ML prediction, policy verification or
claim evaluation.
"""

from collections.abc import Callable
from typing import get_args

from app.agents.human_review_summary import build_review_summary, format_review_summary
from app.workflow.state import ClaimState, HumanApproval, HumanDecision

DECISIONS: tuple[str, ...] = get_args(HumanDecision)

InputFunction = Callable[[str], str]
PrintFunction = Callable[[str], None]


class InvalidDecisionError(ValueError):
    """The reviewer's decision input is not valid."""


def validate_decision(
    decision: str,
    approved_amount: float | None,
    reviewer: str,
    comments: str,
    recommended_payable_amount: float | None,
) -> HumanApproval:
    decision = decision.strip().upper()
    reviewer = reviewer.strip()
    comments = comments.strip()

    if decision not in DECISIONS:
        raise InvalidDecisionError(f"Decision must be one of: {', '.join(DECISIONS)}.")
    if not reviewer:
        raise InvalidDecisionError("Reviewer name is required.")

    if decision == "APPROVED":
        approved_amount = validate_approved_amount(approved_amount, recommended_payable_amount)
    else:
        if approved_amount is not None:
            raise InvalidDecisionError(f"approved_amount must be empty when decision is {decision}.")
        if not comments:
            raise InvalidDecisionError(f"Comments are required when decision is {decision}.")

    return {
        "decision": decision,
        "approved_amount": approved_amount,
        "reviewer": reviewer,
        "comments": comments,
    }


def validate_approved_amount(amount: float | None, recommended: float | None) -> float:
    if recommended is None:
        raise InvalidDecisionError(
            "Cannot approve: the claim has no evaluated payable amount."
        )
    if amount is None:
        raise InvalidDecisionError("approved_amount is required when decision is APPROVED.")
    if amount <= 0:
        raise InvalidDecisionError("approved_amount must be greater than 0.")
    if amount > recommended:
        raise InvalidDecisionError(
            f"approved_amount {amount:,.2f} exceeds the evaluated payable amount {recommended:,.2f}."
        )
    return round(amount, 2)


def parse_amount_input(text: str) -> float | None:
    text = text.strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError as error:
        raise InvalidDecisionError(f"approved_amount '{text}' is not a number.") from error


def prompt_for_decision(
    recommended: float | None, input_fn: InputFunction, print_fn: PrintFunction
) -> HumanApproval:
    """Ask until the reviewer enters a valid decision."""
    while True:
        try:
            decision = input_fn(f"Decision ({' / '.join(DECISIONS)}): ")
            amount_text = input_fn("Approved amount (leave empty unless APPROVED): ")
            reviewer = input_fn("Reviewer name: ")
            comments = input_fn("Comments: ")
            return validate_decision(
                decision, parse_amount_input(amount_text), reviewer, comments, recommended
            )
        except InvalidDecisionError as error:
            print_fn(f"Invalid input: {error} Please try again.")


def human_approval_agent(
    state: ClaimState,
    input_fn: InputFunction = input,
    print_fn: PrintFunction = print,
) -> ClaimState:
    """Present the assessment, capture the reviewer's decision, return human_approval."""
    summary = build_review_summary(state)
    print_fn(format_review_summary(summary))

    recommended = summary["evaluation"]["recommended_payable_amount"]
    return {"human_approval": prompt_for_decision(recommended, input_fn, print_fn)}
