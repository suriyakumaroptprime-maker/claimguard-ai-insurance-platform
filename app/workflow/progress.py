"""Per-agent progress of a claim, derived from the saved workflow state.

Only step statuses are returned here; agent results are in the claim report
(app.services.report), available once the agents have finished.
"""

from typing import Any, Literal, TypedDict

AgentStatus = Literal["pending", "running", "completed", "skipped", "waiting", "failed"]


class AgentProgress(TypedDict):
    key: str
    name: str
    description: str
    status: AgentStatus


# (key, name, description, state key the agent writes, agents it waits for)
AGENTS: list[tuple[str, str, str, str, tuple[str, ...]]] = [
    ("ingestion", "Ingestion", "Verifies the customer and policy", "ingestion_status", ()),
    ("document_understanding", "Document Understanding", "Reads the claim documents",
     "extracted_documents", ("ingestion",)),
    ("policy_verification", "Policy Verification", "Checks the claim against the policy wording",
     "policy_verification", ("document_understanding",)),
    ("fraud_detection", "Fraud Detection", "Screens whether extra investigation is needed",
     "fraud_detection", ("document_understanding",)),
    ("claim_evaluation", "Claim Evaluation", "Calculates the recommended payable amount",
     "claim_evaluation", ("policy_verification", "fraud_detection")),
    ("human_approval", "Human Approval", "A claims reviewer makes the final decision",
     "human_approval", ()),
]

FINISHED_WORKFLOW = {"AWAITING_HUMAN_REVIEW", "MORE_INFORMATION_REQUESTED", "COMPLETED"}


def agent_status(key: str, state: dict[str, Any], statuses: dict[str, AgentStatus],
                 output_key: str, prerequisites: tuple[str, ...]) -> AgentStatus:
    workflow_status = state.get("workflow_status")

    if output_key in state:
        failed = key == "ingestion" and state.get("ingestion_status") == "FAILED"
        return "failed" if failed else "completed"
    if workflow_status == "INGESTION_FAILED":
        return "skipped"
    if key == "claim_evaluation" and workflow_status in FINISHED_WORKFLOW:
        return "skipped"  # claims processed before Agent 5 ran for every claim
    if key == "human_approval":
        return "waiting" if workflow_status == "AWAITING_HUMAN_REVIEW" else "pending"

    prerequisites_done = all(statuses.get(p) == "completed" for p in prerequisites)
    if workflow_status == "ERROR" and prerequisites_done:
        return "failed"
    if workflow_status == "RUNNING" and prerequisites_done:
        return "running"
    return "pending"


def claim_progress(state: dict[str, Any]) -> list[AgentProgress]:
    statuses: dict[str, AgentStatus] = {}
    progress: list[AgentProgress] = []
    for key, name, description, output_key, prerequisites in AGENTS:
        statuses[key] = agent_status(key, state, statuses, output_key, prerequisites)
        progress.append({"key": key, "name": name, "description": description, "status": statuses[key]})
    return progress
