"""Starting claim processing: store uploads, create the record, run the workflow."""

import logging
import time
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import BackgroundTasks, HTTPException, UploadFile

from app.workflow.state import ClaimState
from app.services.text_extraction import IMAGE_SUFFIXES, PDF_SUFFIX
from app.observability import metrics, tracing
from app.services.repository import WorkflowRepository
from app.workflow.claim_workflow import workflow_steps

logger = logging.getLogger(__name__)

UPLOAD_ROOT = Path(__file__).resolve().parents[2] / "uploads"
ALLOWED_SUFFIXES = {PDF_SUFFIX, *IMAGE_SUFFIXES}  # the types Agent 2 can read
MAX_FILES = 10
MAX_FILE_BYTES = 10 * 1024 * 1024


def validate_uploads(files: list[UploadFile]) -> None:
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one document.")
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=400, detail=f"Upload at most {MAX_FILES} documents.")
    for upload in files:
        suffix = Path(upload.filename or "").suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            raise HTTPException(
                status_code=400,
                detail=f"'{upload.filename}' is not supported. Upload PDF, PNG or JPG files.",
            )
        if upload.size is not None and upload.size > MAX_FILE_BYTES:
            raise HTTPException(status_code=400, detail=f"'{upload.filename}' is larger than 10 MB.")


def save_uploads(claim_id: UUID, files: list[UploadFile]) -> list[str]:
    folder = UPLOAD_ROOT / str(claim_id)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for upload in files:
        path = folder / Path(upload.filename or "document").name  # drop client-side folders
        path.write_bytes(upload.file.read())
        paths.append(str(path))
    return paths


def process_claim(claim_id: UUID, state: ClaimState, repository: WorkflowRepository) -> None:
    """Run the workflow in the background, saving the state after every step.

    The whole run is one LangSmith trace (root run id = claim_id) with one run per agent.
    """
    started = time.perf_counter()
    metrics.claim_started()
    context = {"claim_id": claim_id, "workflow_id": claim_id, "thread_id": claim_id, "policy_no": state["policy_no"]}
    with tracing.trace_attributes(**context), \
            tracing.observe("claim_workflow", run_id=tracing.claim_trace_id(claim_id),
                            inputs={"claim_id": str(claim_id), "policy_no": state["policy_no"],
                                    "documents": len(state["documents"])}) as trace:
        try:
            for step_state in workflow_steps(state["customer_id"], state["policy_no"], state["documents"]):
                state = step_state
                repository.save_state(claim_id, state)
        except Exception:  # keep the claim record consistent whatever an agent raises
            logger.exception("Workflow failed for claim %s", claim_id)
            state = state | {"workflow_status": "ERROR"}
            repository.save_state(claim_id, state)

        insurance_type = (state.get("policy") or {}).get("insurance_type_code")
        trace.update(
            outputs={"workflow_status": state["workflow_status"]},
            metadata={"workflow_status": state["workflow_status"], "insurance_type": insurance_type},
        )

    duration = time.perf_counter() - started
    metrics.claim_finished(state["workflow_status"], duration)
    logger.info("Claim %s workflow finished: %s in %.1fs", claim_id, state["workflow_status"], duration)
    # No flush here: runs upload in the background, so a slow or unreachable
    # LangSmith cannot hold up claim processing. The API flushes on shutdown.


def start_claim_processing(
    customer_id: str,
    policy_no: str,
    files: list[UploadFile],
    repository: WorkflowRepository,
    background_tasks: BackgroundTasks,
) -> UUID:
    validate_uploads(files)
    claim_id = uuid4()
    state: ClaimState = {
        "customer_id": customer_id,
        "policy_no": policy_no,
        "documents": save_uploads(claim_id, files),
        "workflow_status": "RUNNING",
    }
    repository.create(claim_id, state)
    background_tasks.add_task(process_claim, claim_id, state, repository)
    return claim_id
