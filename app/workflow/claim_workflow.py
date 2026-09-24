"""LangGraph workflow connecting the existing ClaimGuard agents.

Agent 1 -> router -> Agent 2 -> (Agent 3 || Agent 4) -> Agent 5 -> stop for human review.
The router stops the workflow only when Agent 1 cannot verify the customer and
policy. Every other claim goes through all agents; the coverage and investigation
results are passed to the human reviewer. Agent 6 (the human decision) is
captured later through the API.
"""

from collections.abc import Callable, Iterator
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agents.claim_evaluation import claim_evaluation_agent
from app.agents.document_extraction import document_agent
from app.agents.fraud_detection import fraud_detection_agent
from app.agents.ingestion import ingestion_agent
from app.agents.policy_verification import policy_verification_agent
from app.workflow.state import ClaimState
from app.observability import tracing
from app.observability.agents import instrument_agent

Node = Callable[[ClaimState], ClaimState]

AGENT_NODES: dict[str, Node] = {
    "ingestion": ingestion_agent,
    "document_understanding": document_agent,
    "policy_verification": policy_verification_agent,
    "fraud_detection": fraud_detection_agent,
    "claim_evaluation": claim_evaluation_agent,
}


def route_after_ingestion(state: ClaimState) -> str:
    return "document_understanding" if state.get("ingestion_status") == "SUCCESS" else "ingestion_failed"


def ingestion_failed(state: ClaimState) -> ClaimState:
    return {"workflow_status": "INGESTION_FAILED"}


def await_human_review(state: ClaimState) -> ClaimState:
    return {"workflow_status": "AWAITING_HUMAN_REVIEW"}


def build_workflow(nodes: dict[str, Node] | None = None) -> Any:
    nodes = AGENT_NODES | (nodes or {})
    graph = StateGraph(ClaimState)

    for name, node in nodes.items():
        graph.add_node(name, instrument_agent(name, node))
    graph.add_node("ingestion_failed", ingestion_failed)
    graph.add_node("await_human_review", await_human_review)

    graph.add_edge(START, "ingestion")
    graph.add_conditional_edges(
        "ingestion", route_after_ingestion, ["document_understanding", "ingestion_failed"]
    )
    graph.add_edge("ingestion_failed", END)

    # Agents 3 and 4 run in parallel; Agent 5 waits for both.
    graph.add_edge("document_understanding", "policy_verification")
    graph.add_edge("document_understanding", "fraud_detection")
    graph.add_edge(["policy_verification", "fraud_detection"], "claim_evaluation")

    graph.add_edge("claim_evaluation", "await_human_review")
    graph.add_edge("await_human_review", END)
    return graph.compile()


def initial_state(customer_id: str, policy_no: str, documents: list[str]) -> ClaimState:
    return {
        "customer_id": customer_id,
        "policy_no": policy_no,
        "documents": documents,
        "workflow_status": "RUNNING",
    }


def run_workflow(
    customer_id: str, policy_no: str, documents: list[str], workflow: Any | None = None
) -> ClaimState:
    with tracing.framework_tracing_disabled():
        return (workflow or build_workflow()).invoke(initial_state(customer_id, policy_no, documents))


def workflow_steps(
    customer_id: str, policy_no: str, documents: list[str], workflow: Any | None = None
) -> Iterator[ClaimState]:
    """Yield the full state after each step, so progress can be saved while it runs.

    Agents 3 and 4 run in the same step, so they appear together.
    """
    # LangGraph would auto-trace the full state (documents, personal data) to LangSmith.
    with tracing.framework_tracing_disabled():
        yield from (workflow or build_workflow()).stream(
            initial_state(customer_id, policy_no, documents), stream_mode="values"
        )
