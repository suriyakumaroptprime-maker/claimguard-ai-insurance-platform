from unittest.mock import MagicMock, patch

import groq
import httpx
import pytest
from pydantic import BaseModel

from app.services.llm import DEFAULT_MODEL, LlmError, estimated_cost, parse_structured, strict_schema


class Item(BaseModel):
    name: str


class Answer(BaseModel):
    text: str
    items: list[Item]
    note: str | None


def raw_response(content: str | None, finish_reason: str = "stop", retries: int = 0) -> MagicMock:
    choice = MagicMock(finish_reason=finish_reason)
    choice.message.content = content
    completion = MagicMock(choices=[choice])
    completion.usage = MagicMock(prompt_tokens=120, completion_tokens=30, total_tokens=150)
    return MagicMock(parse=MagicMock(return_value=completion), retries_taken=retries)


def mock_client(response: MagicMock | None = None, error: Exception | None = None) -> MagicMock:
    client = MagicMock()
    create = client.chat.completions.with_raw_response.create
    create.return_value = response
    create.side_effect = error
    return client


def run(client: MagicMock) -> Answer:
    with patch("app.services.llm.get_client", return_value=client), patch("app.services.llm.get_model", return_value=DEFAULT_MODEL):
        return parse_structured("system prompt", "user content", Answer)


def test_returns_parsed_output() -> None:
    client = mock_client(raw_response('{"text": "ok", "items": [{"name": "a"}], "note": null}'))

    assert run(client) == Answer(text="ok", items=[Item(name="a")], note=None)
    kwargs = client.chat.completions.with_raw_response.create.call_args.kwargs
    assert kwargs["model"] == DEFAULT_MODEL
    assert kwargs["messages"] == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "user content"},
    ]
    json_schema = kwargs["response_format"]["json_schema"]
    assert json_schema["name"] == "Answer" and json_schema["strict"] is True


def test_strict_schema_closes_every_object() -> None:
    schema = strict_schema(Answer.model_json_schema())

    assert schema["additionalProperties"] is False
    assert schema["$defs"]["Item"]["additionalProperties"] is False
    assert set(schema["required"]) == {"text", "items", "note"}


def test_api_error_raises_llm_error() -> None:
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    client = mock_client(error=groq.APIConnectionError(request=request))

    with pytest.raises(LlmError, match="LLM request failed"):
        run(client)


def test_missing_api_key_raises_llm_error() -> None:
    client = mock_client(error=groq.GroqError("The api_key client option must be set"))

    with pytest.raises(LlmError, match="LLM request failed"):
        run(client)


def test_truncated_output_raises_llm_error() -> None:
    with pytest.raises(LlmError, match="no structured output"):
        run(mock_client(raw_response('{"text": "o', finish_reason="length")))


def test_invalid_output_raises_llm_error() -> None:
    with pytest.raises(LlmError, match="invalid structured output"):
        run(mock_client(raw_response('{"text": 5}')))


def test_estimated_cost_uses_configured_prices(monkeypatch) -> None:
    usage = MagicMock(prompt_tokens=1_000_000, completion_tokens=500_000)
    monkeypatch.delenv("LLM_INPUT_COST_PER_MILLION_TOKENS", raising=False)
    assert estimated_cost(usage) is None  # no prices configured: no invented cost

    monkeypatch.setenv("LLM_INPUT_COST_PER_MILLION_TOKENS", "0.15")
    monkeypatch.setenv("LLM_OUTPUT_COST_PER_MILLION_TOKENS", "0.60")
    assert estimated_cost(usage) == pytest.approx({"input": 0.15, "output": 0.30, "total": 0.45})
