"""LangSmith tracing for the claim workflow, the agents and the LLM calls.

Enabled when LANGSMITH_TRACING=true and LANGSMITH_API_KEY is set (LANGSMITH_ENDPOINT
and LANGSMITH_PROJECT are read by the SDK). Every call here is fail-safe: if
LangSmith is missing, misconfigured or unreachable, claim processing continues.

LangGraph would otherwise auto-trace every graph run with the full workflow state
(document text, names, diagnoses). `framework_tracing_disabled()` turns that off;
only the explicit runs below are sent, and they carry summaries (IDs, statuses,
counts, amounts). Prompt and document content is sent only when
LANGSMITH_CAPTURE_CONTENT=true.
"""

import logging
import os
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from functools import cache
from typing import Any
from uuid import UUID

import langsmith as ls
from dotenv import load_dotenv
from langsmith.run_helpers import get_tracing_context

from app.services.database import ENV_FILE

logger = logging.getLogger(__name__)

METADATA_CHARS = 200


def _env(name: str, default: str = "") -> str:
    load_dotenv(ENV_FILE)
    return os.getenv(name, default)


def capture_content() -> bool:
    return _env("LANGSMITH_CAPTURE_CONTENT", "false").lower() == "true"


@cache
def get_client() -> ls.Client | None:
    if _env("LANGSMITH_TRACING", "false").lower() != "true" or not _env("LANGSMITH_API_KEY"):
        return None
    try:
        return ls.Client()  # reads LANGSMITH_API_KEY / LANGSMITH_ENDPOINT
    except Exception:
        logger.warning("LangSmith could not start; tracing is disabled", exc_info=True)
        return None


def claim_trace_id(claim_id: object) -> str | None:
    """The claim id is the root run id, so a claim's trace is easy to find and score later."""
    try:
        return str(UUID(str(claim_id)))
    except ValueError:
        logger.warning("Claim id is not a UUID; the trace gets a generated id")
        return None


def flush() -> None:
    """Blocking upload of pending runs. Only for shutdown and one-off scripts, never per request."""
    client = get_client()
    if client is None:
        return
    try:
        client.flush()
    except Exception:
        logger.warning("LangSmith flush failed", exc_info=True)


def _current_metadata() -> dict[str, Any] | None:
    # tracing_context does not merge with the enclosing context, so metadata is carried forward explicitly.
    return get_tracing_context().get("metadata")


def framework_tracing_disabled() -> AbstractContextManager[None]:
    """Stop LangGraph/LangChain auto-tracing (full state) while graph code runs."""
    try:
        return ls.tracing_context(enabled=False, metadata=_current_metadata())
    except Exception:
        logger.warning("Could not disable LangGraph auto-tracing", exc_info=True)
        return nullcontext()


class Observation:
    """Wraps a LangSmith run; updates are ignored when tracing is off or failing."""

    def __init__(self, run: Any | None) -> None:
        self._run = run

    def update(self, *, outputs: dict[str, Any] | None = None, metadata: dict[str, Any] | None = None,
               usage_metadata: dict[str, Any] | None = None) -> None:
        if self._run is None:
            return
        try:
            if outputs is not None:
                self._run.add_outputs(outputs)
            if metadata:
                self._run.add_metadata(metadata)
            if usage_metadata:
                self._run.set(usage_metadata=usage_metadata)
        except Exception:
            logger.warning("LangSmith update failed", exc_info=True)


def _exit_all(managers: list[Any], error: BaseException | None) -> None:
    for manager in reversed(managers):
        try:
            manager.__exit__(type(error) if error else None, error, error.__traceback__ if error else None)
        except Exception:
            logger.warning("LangSmith run could not be closed", exc_info=True)


@contextmanager
def observe(
    name: str,
    *,
    run_type: str = "chain",
    run_id: str | None = None,
    inputs: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> Iterator[Observation]:
    """Record a LangSmith run, nested under the current one. Errors in the body are recorded and re-raised."""
    client = get_client()
    managers: list[Any] = []
    run = None
    if client is not None:
        try:
            # Explicit runs stay on even inside framework_tracing_disabled().
            enabled = ls.tracing_context(enabled=True, client=client, metadata=_current_metadata())
            enabled.__enter__()
            managers.append(enabled)
            trace = ls.trace(name, run_type=run_type, inputs=inputs or {}, metadata=metadata,
                             client=client, run_id=run_id)
            run = trace.__enter__()
            managers.append(trace)
        except Exception:
            logger.warning("LangSmith run could not start", exc_info=True)
            _exit_all(managers, None)
            managers, run = [], None

    handle = Observation(run)
    try:
        yield handle
    except BaseException as error:
        _exit_all(managers, error)
        raise
    _exit_all(managers, None)


@contextmanager
def trace_attributes(**metadata: Any) -> Iterator[None]:
    """Attach metadata (claim_id, policy_no, thread_id, ...) to every run started inside."""
    manager = None
    if get_client() is not None:
        try:
            clean = {key: str(value)[:METADATA_CHARS] for key, value in metadata.items() if value is not None}
            manager = ls.tracing_context(metadata=clean)
            manager.__enter__()
        except Exception:
            logger.warning("LangSmith metadata could not be set", exc_info=True)
            manager = None
    try:
        yield
    except BaseException as error:
        _exit_all([manager] if manager else [], error)
        raise
    _exit_all([manager] if manager else [], None)
