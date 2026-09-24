"""LLM assessment of whether retrieved policy wording supports a claim."""

from pydantic import BaseModel, Field

from app.services.llm import parse_structured
from app.workflow.state import CoverageStatus
from app.rag.vector_store import PolicyChunk

SYSTEM_PROMPT = """You verify whether an insurance claim is supported by the customer's policy.
Use ONLY the policy excerpts provided. Never assume cover that is not written in them.

Status:
- COVERED: the excerpts explicitly cover the claimed event or loss and no excerpt excludes it.
- NOT_COVERED: the excerpts explicitly exclude the claim or place it outside the stated cover.
- INSUFFICIENT_EVIDENCE: the excerpts do not clearly decide either way.

Rules:
- evidence_chunk_ids must list the chunk_id of every excerpt your result relies on.
- coverage_limit only if a limit or sum insured is stated in the excerpts.
- Do not detect fraud, calculate a payout, or approve or reject the claim."""


class CoverageAssessment(BaseModel):
    status: CoverageStatus
    coverage_found: bool = Field(description="True if the excerpts contain cover for the claimed event or loss.")
    coverage_type: str | None = Field(description="Policy cover section that applies, e.g. 'Own damage'.")
    covered_items: list[str] = Field(description="Claimed items or losses the excerpts cover.")
    exclusions_triggered: list[str] = Field(description="Exclusions in the excerpts that apply to this claim.")
    coverage_limit: str | None = Field(description="Limit or sum insured as stated in the excerpts.")
    evidence_chunk_ids: list[int]


def format_excerpts(chunks: list[PolicyChunk]) -> str:
    return "\n".join(
        f'<excerpt chunk_id="{chunk["chunk_id"]}" section="{chunk["section"]}">\n'
        f'{chunk["content"]}\n</excerpt>'
        for chunk in chunks
    )


def assess_coverage(claim_summary: str, chunks: list[PolicyChunk]) -> CoverageAssessment:
    user_content = (
        f"<claim>\n{claim_summary}\n</claim>\n\n"
        f"<policy_excerpts>\n{format_excerpts(chunks)}\n</policy_excerpts>"
    )
    return parse_structured(SYSTEM_PROMPT, user_content, CoverageAssessment)
