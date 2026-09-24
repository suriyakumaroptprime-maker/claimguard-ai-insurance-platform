"""Shared Groq client and structured-output call used by the agents."""

import logging
import os
from functools import cache
from typing import Any, TypeVar

import groq
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from app.services.database import ENV_FILE
from app.observability import tracing

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "openai/gpt-oss-120b"  # supports strict JSON-schema output on Groq

T = TypeVar("T", bound=BaseModel)


class LlmError(Exception):
    """The LLM call failed or returned no usable structured output."""


@cache
def get_client() -> groq.Groq:
    load_dotenv(ENV_FILE)
    return groq.Groq()  # reads GROQ_API_KEY


def get_model() -> str:
    load_dotenv(ENV_FILE)
    return os.getenv("GROQ_MODEL", DEFAULT_MODEL)


def strict_schema(node: Any) -> Any:
    """Groq strict mode requires additionalProperties: false on every object."""
    if isinstance(node, dict):
        node = {key: strict_schema(value) for key, value in node.items()}
        if node.get("type") == "object":
            node["additionalProperties"] = False
    elif isinstance(node, list):
        node = [strict_schema(item) for item in node]
    return node


def estimated_cost(usage: Any) -> dict[str, float] | None:
    """Cost from optional per-million-token prices in .env; None when prices are not configured."""
    input_price = os.getenv("LLM_INPUT_COST_PER_MILLION_TOKENS")
    output_price = os.getenv("LLM_OUTPUT_COST_PER_MILLION_TOKENS")
    if usage is None or not input_price or not output_price:
        return None
    input_cost = usage.prompt_tokens * float(input_price) / 1_000_000
    output_cost = usage.completion_tokens * float(output_price) / 1_000_000
    return {"input": input_cost, "output": output_cost, "total": input_cost + output_cost}


def usage_metadata(usage: Any) -> dict[str, Any] | None:
    """Token usage (and cost, when prices are configured) in LangSmith's format."""
    if usage is None:
        return None
    metadata = {
        "input_tokens": usage.prompt_tokens,
        "output_tokens": usage.completion_tokens,
        "total_tokens": usage.total_tokens,
    }
    cost = estimated_cost(usage)
    if cost:
        metadata |= {"input_cost": cost["input"], "output_cost": cost["output"], "total_cost": cost["total"]}
    return metadata


def generation_input(system: str, user_content: str, output_format: type[BaseModel]) -> dict[str, Any]:
    # Claim documents contain personal and medical data, so content is opt-in.
    if tracing.capture_content():
        return {"system": system, "user": user_content}
    return {"output_schema": output_format.__name__, "system_chars": len(system), "user_chars": len(user_content)}


def parse_structured(system: str, user_content: str, output_format: type[T]) -> T:
    model = get_model()
    with tracing.observe(
        f"llm_{output_format.__name__}",
        run_type="llm",
        inputs=generation_input(system, user_content, output_format),
        metadata={"ls_provider": "groq", "ls_model_name": model, "output_schema": output_format.__name__},
    ) as generation:
        try:
            raw = get_client().chat.completions.with_raw_response.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_content},
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": output_format.__name__,
                        "schema": strict_schema(output_format.model_json_schema()),
                        "strict": True,
                    },
                },
            )
            completion = raw.parse()
        except groq.GroqError as error:  # includes a missing GROQ_API_KEY
            logger.exception("LLM request failed")
            raise LlmError("LLM request failed.") from error

        choice = completion.choices[0]
        usage = completion.usage
        generation.update(
            usage_metadata=usage_metadata(usage),
            metadata={"finish_reason": choice.finish_reason, "retries": raw.retries_taken},
        )
        if choice.finish_reason != "stop" or not choice.message.content:
            raise LlmError("LLM returned no structured output.")
        try:
            parsed = output_format.model_validate_json(choice.message.content)
        except ValidationError as error:
            logger.exception("LLM output did not match the schema")
            raise LlmError("LLM returned invalid structured output.") from error

        generation.update(outputs=parsed.model_dump() if tracing.capture_content() else {"parsed": True})
        return parsed
