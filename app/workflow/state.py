"""Shared state passed between ClaimGuard agents."""

from typing import Any, Literal, TypedDict

IngestionStatus = Literal["SUCCESS", "FAILED"]


class ExtractedField(TypedDict):
    value: str
    confidence: float


class ExtractedDocument(TypedDict):
    file_name: str
    document_type: str
    extraction_method: str | None
    raw_text: str
    fields: dict[str, ExtractedField]
    evidence: dict[str, str]
    confidence: float
    error: str | None


class ClaimField(TypedDict):
    value: str
    confidence: float
    source_file: str
    evidence: str


class ClaimDetails(TypedDict):
    insurance_type: str | None
    fields: dict[str, ClaimField]


CoverageStatus = Literal["COVERED", "NOT_COVERED", "INSUFFICIENT_EVIDENCE"]


class PolicyVerification(TypedDict):
    status: CoverageStatus
    coverage_found: bool
    coverage_type: str | None
    covered_items: list[str]
    exclusions_triggered: list[str]
    coverage_limit: str | None
    evidence: list[dict[str, Any]]  # retrieved policy chunks the result is based on
    error: str | None


FraudStatus = Literal["CLEAR", "INVESTIGATION_REQUIRED"]


class FraudFeatures(TypedDict):
    values: dict[str, Any]  # model input features, after training imputation
    imputed_features: list[str]  # features filled with training imputation values
    invalid_features: list[str]  # values present in the claim but unusable
    missing_required_features: list[str]


class FraudDetection(TypedDict):
    status: FraudStatus
    investigation_required: bool
    probability: float | None
    model: dict[str, Any]
    error: str | None


EvaluationStatus = Literal[
    "CALCULATED",
    "NOT_COVERED",
    "COVERAGE_NOT_VERIFIED",
    "MISSING_DAMAGE_AMOUNT",
    "MISSING_COVERAGE_LIMIT",
]


class Deduction(TypedDict):
    type: Literal["non_covered", "deductible", "above_coverage_limit"]
    amount: float
    source: str


class ClaimEvaluation(TypedDict):
    estimated_damage_amount: float | None
    covered_damage_amount: float | None
    deductions: list[Deduction]
    recommended_payable_amount: float | None
    coverage_limit: float | None
    evaluation_status: EvaluationStatus


HumanDecision = Literal["APPROVED", "REJECTED", "REQUEST_MORE_INFORMATION"]


class HumanApproval(TypedDict):
    decision: HumanDecision
    approved_amount: float | None
    reviewer: str
    comments: str


WorkflowStatus = Literal[
    "RUNNING",
    "INGESTION_FAILED",
    "AWAITING_HUMAN_REVIEW",
    "MORE_INFORMATION_REQUESTED",
    "COMPLETED",
    "ERROR",
]


class ClaimState(TypedDict, total=False):
    # Set by the workflow router only
    workflow_status: WorkflowStatus

    # Inputs
    customer_id: str
    policy_no: str
    documents: list[str]  # file paths of submitted claim documents

    # Ingestion Agent outputs
    customer: dict[str, Any] | None
    policy: dict[str, Any] | None
    ingestion_status: IngestionStatus
    errors: list[str]

    # Document Understanding Agent outputs
    extracted_documents: list[ExtractedDocument]
    claim_details: ClaimDetails

    # Policy Verification Agent output
    policy_verification: PolicyVerification

    # Fraud Detection Agent outputs
    fraud_features: FraudFeatures
    fraud_detection: FraudDetection

    # Claim Evaluation Agent output
    claim_evaluation: ClaimEvaluation

    # Human Approval output
    human_approval: HumanApproval
