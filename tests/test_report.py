from uuid import UUID

from app.services.report import build_claim_report

FINISHED_STATE = {
    "workflow_status": "AWAITING_HUMAN_REVIEW",
    "claim_details": {"insurance_type": "HEALTH", "fields": {
        "claimed_amount": {"value": "Rs. 1,48,500", "confidence": 0.9},
        "diagnosis": {"value": "Acute appendicitis", "confidence": 0.9},
    }},
    "extracted_documents": [
        {"file_name": "bill.pdf", "document_type": "hospital_bill", "extraction_method": "pdf_text",
         "fields": {"bill_amount": {}}, "error": None},
        {"file_name": "photo.png", "document_type": "unknown", "extraction_method": None,
         "fields": {}, "error": "OCR failed."},
    ],
    "policy_verification": {"status": "COVERED", "coverage_type": "Hospitalisation",
                            "covered_items": ["Appendectomy"], "exclusions_triggered": [],
                            "coverage_limit": "25 lakh", "error": None,
                            "evidence": [{"chunk_id": 1, "section": "2. Coverage Rules", "content": "x" * 500}]},
    "fraud_detection": {"status": "INVESTIGATION_REQUIRED", "probability": 0.69,
                        "model": {"estimator": "LogisticRegression"}, "error": None},
    "claim_evaluation": {"evaluation_status": "CALCULATED", "estimated_damage_amount": 148500.0,
                         "covered_damage_amount": 148500.0, "deductions": [],
                         "recommended_payable_amount": 148500.0, "coverage_limit": 2500000.0},
}


def test_report_sections() -> None:
    report = build_claim_report(FINISHED_STATE)

    assert report["claim_details"] == {"claimed_amount": "Rs. 1,48,500", "diagnosis": "Acute appendicitis"}
    assert [(d["file_name"], d["verified"]) for d in report["documents"]] == [("bill.pdf", True), ("photo.png", False)]
    assert report["documents"][1]["error"] == "OCR failed."
    assert report["policy_verification"]["result"] == "SUCCESS"
    assert len(report["policy_verification"]["policy_evidence"][0]["excerpt"]) == 240
    assert report["ml_verification"] == {"result": "FAILURE", "status": "INVESTIGATION_REQUIRED",
                                         "model": "LogisticRegression", "note": None}
    assert report["claim_evaluation"]["predicted_payable_amount"] == 148500.0
    assert report["claim_evaluation"]["claimed_amount"] == "Rs. 1,48,500"
    assert report["human_review"] == {"status": "PENDING"}


def test_policy_not_covered_is_failure() -> None:
    state = FINISHED_STATE | {"policy_verification": {"status": "INSUFFICIENT_EVIDENCE", "evidence": [],
                                                      "error": "No claim details to verify."}}

    result = build_claim_report(state)["policy_verification"]

    assert result["result"] == "FAILURE"
    assert result["note"] == "No claim details to verify."


def test_missing_steps_are_not_run() -> None:
    report = build_claim_report({"workflow_status": "INGESTION_FAILED"})

    assert report["documents"] == []
    assert report["policy_verification"] == {"result": "NOT_RUN"}
    assert report["ml_verification"] == {"result": "NOT_RUN"}
    assert report["claim_evaluation"] == {"result": "NOT_RUN", "claimed_amount": None}


def test_decision_is_included() -> None:
    state = FINISHED_STATE | {"human_approval": {"decision": "APPROVED", "approved_amount": 140000.0,
                                                 "reviewer": "Priya", "comments": "Verified"}}

    assert build_claim_report(state)["human_review"] == {
        "status": "DECIDED", "decision": "APPROVED", "approved_amount": 140000.0, "comments": "Verified",
    }


def test_report_endpoint(portal_client, portal_repository) -> None:
    portal_repository.add(UUID(int=1), "CUS-M001", FINISHED_STATE)

    body = portal_client.get(f"/me/claims/{UUID(int=1)}/report").json()

    assert body["report"]["claim_evaluation"]["predicted_payable_amount"] == 148500.0
    assert "reviewer" not in str(body["report"]["human_review"])


def test_report_not_available_while_running(portal_client, portal_repository) -> None:
    portal_repository.add(UUID(int=1), "CUS-M001", {"workflow_status": "RUNNING"})

    assert portal_client.get(f"/me/claims/{UUID(int=1)}/report").status_code == 409


def test_report_of_another_customer_is_hidden(portal_client, portal_repository) -> None:
    portal_repository.add(UUID(int=2), "CUS-H001", FINISHED_STATE)

    assert portal_client.get(f"/me/claims/{UUID(int=2)}/report").status_code == 404
