from __future__ import annotations

import json

import pytest
from pydantic import BaseModel

from app.config import Settings, build_llm_provider
from app.providers.nvidia import NvidiaLLMProvider


class Answer(BaseModel):
    answer: str


class FakeResponse:
    def __init__(self, payload: dict[str, object], status_code: int = 200) -> None:
        self.payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            import httpx

            request = httpx.Request("POST", "https://example.test")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("request failed", request=request, response=response)

    def json(self) -> dict[str, object]:
        return self.payload


class FakeHTTPClient:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.responses = responses
        self.calls: list[dict[str, object]] = []

    async def post(self, _url: str, **kwargs: object) -> FakeResponse:
        self.calls.append(kwargs)
        return self.responses.pop(0)


def settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "llm_provider": "nvidia",
        "nvidia_api_key": "test-key",
        "nvidia_model": "test-model",
        "nvidia_max_retries": 1,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def response(content: str, usage: dict[str, int] | None = None) -> FakeResponse:
    payload: dict[str, object] = {
        "choices": [{"message": {"content": content}}],
    }
    if usage:
        payload["usage"] = usage
    return FakeResponse(payload)


@pytest.mark.asyncio
async def test_nvidia_provider_validates_structured_json() -> None:
    client = FakeHTTPClient([response(json.dumps({"answer": "verified"}), {"total_tokens": 12})])
    provider = NvidiaLLMProvider(settings(), client)

    result = await provider.generate_structured("system", "user", Answer)

    assert result.status == "available"
    assert result.value is not None
    assert result.value.answer == "verified"
    assert result.usage == {"total_tokens": 12}
    request = client.calls[0]["json"]
    assert request["model"] == "test-model"  # type: ignore[index]
    assert request["response_format"] == {"type": "json_object"}  # type: ignore[index]
    assert request["max_tokens"] == 4096  # type: ignore[index]
    messages = request["messages"]  # type: ignore[index]
    assert messages[1] == {"role": "user", "content": "user"}
    instructions, schema = messages[0]["content"].split("\n", 2)[1:]
    assert "Return only valid JSON" in instructions
    assert "Do not include Markdown fences, commentary" in instructions
    assert json.loads(schema) == Answer.model_json_schema()


@pytest.mark.asyncio
async def test_nvidia_provider_retries_invalid_json() -> None:
    client = FakeHTTPClient([
        response("not json"),
        response(json.dumps({"answer": "recovered"})),
    ])
    provider = NvidiaLLMProvider(settings(), client)

    result = await provider.generate_structured("system", "user", Answer)

    assert result.status == "available"
    assert result.value is not None
    assert result.value.answer == "recovered"
    assert len(client.calls) == 2
    second_messages = client.calls[1]["json"]["messages"]  # type: ignore[index]
    assert "valid JSON" in second_messages[0]["content"]
    for call in client.calls:
        request = call["json"]
        content = request["messages"][0]["content"]  # type: ignore[index]
        schema = content.split("\n", 2)[2]
        decoded_schema, _ = json.JSONDecoder().raw_decode(schema)
        assert decoded_schema == Answer.model_json_schema()
        assert request["max_tokens"] == 4096  # type: ignore[index]


@pytest.mark.asyncio
async def test_nvidia_provider_returns_safe_schema_failure() -> None:
    client = FakeHTTPClient([response(json.dumps({"wrong": "shape"})), response(json.dumps({"wrong": "shape"}))])
    provider = NvidiaLLMProvider(settings(), client)

    result = await provider.generate_structured("system", "user", Answer)

    assert result.status == "failed"
    assert result.value is None
    assert result.error_code == "nvidia_schema_invalid"
    assert result.warning is not None
    assert "schema" in result.warning


@pytest.mark.asyncio
async def test_nvidia_provider_generates_plain_text_chat_reply() -> None:
    client = FakeHTTPClient([response("  Grounded chat reply.  ", {"total_tokens": 21})])
    provider = NvidiaLLMProvider(settings(chat_max_tokens=512), client)

    result = await provider.generate_text(
        "system prompt",
        [{"role": "user", "content": "hello"}, {"role": "assistant", "content": "hi"}, {"role": "user", "content": "again"}],
    )

    assert result.status == "available"
    assert result.provider == "nvidia"
    assert result.value == "Grounded chat reply."
    assert result.usage == {"total_tokens": 21}
    request = client.calls[0]["json"]
    assert request["max_tokens"] == 512  # type: ignore[index]
    assert "response_format" not in request  # type: ignore[operator]
    assert request["messages"][0] == {"role": "system", "content": "system prompt"}  # type: ignore[index]
    assert request["messages"][1:] == [  # type: ignore[index]
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi"},
        {"role": "user", "content": "again"},
    ]


@pytest.mark.asyncio
async def test_nvidia_provider_chat_retries_bad_content_and_rejects_bad_roles() -> None:
    client = FakeHTTPClient([
        response("   "),
        response("Recovered reply."),
    ])
    provider = NvidiaLLMProvider(settings(), client)

    recovered = await provider.generate_text("system", [{"role": "user", "content": "hello"}])
    assert recovered.status == "available"
    assert recovered.value == "Recovered reply."
    assert len(client.calls) == 2
    assert "Respond with plain text only." in client.calls[1]["json"]["messages"][0]["content"]  # type: ignore[index]

    calls_before = len(client.calls)
    invalid = await provider.generate_text("system", [{"role": "tool", "content": "nope"}])
    assert invalid.status == "failed"
    assert invalid.value is None
    assert invalid.error_code == "nvidia_invalid_request"
    assert len(client.calls) == calls_before


def test_missing_nvidia_key_does_not_construct_provider() -> None:
    assert build_llm_provider(Settings(llm_provider="nvidia")) is None


@pytest.mark.asyncio
async def test_nvidia_provider_retries_overloaded_and_succeeds() -> None:
    client = FakeHTTPClient([
        FakeResponse({"error": "ResourceExhausted"}, status_code=503),
        FakeResponse({"error": "ResourceExhausted"}, status_code=503),
        response(json.dumps({"answer": "recovered"})),
    ])
    provider = NvidiaLLMProvider(settings(nvidia_max_retries=4), client)

    result = await provider.generate_structured("system", "user", Answer)

    assert result.status == "available"
    assert result.value is not None
    assert result.value.answer == "recovered"
    assert len(client.calls) == 3


@pytest.mark.asyncio
async def test_nvidia_provider_does_not_retry_auth_failure() -> None:
    client = FakeHTTPClient([
        FakeResponse({"error": "unauthorized"}, status_code=401),
        response(json.dumps({"answer": "never"})),
    ])
    provider = NvidiaLLMProvider(settings(), client)

    result = await provider.generate_structured("system", "user", Answer)

    assert result.status == "failed"
    assert result.error_code == "nvidia_auth_failed"
    assert len(client.calls) == 1
