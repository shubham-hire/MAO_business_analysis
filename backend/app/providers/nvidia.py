from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.providers.protocols import LLMProvider, ProviderResponse


STRUCTURED_MAX_TOKENS = 4096
CHAT_MAX_TOKENS = 900
TRANSIENT_STATUSES = {429, 502, 503, 504}
BACKOFF_SECONDS = (0.5, 1.0, 2.0, 4.0)


class NvidiaProviderError(RuntimeError):
    """A safe, user-facing provider failure without secret request details."""

    def __init__(self, message: str, code: str = "nvidia_provider_failed") -> None:
        super().__init__(message)
        self.code = code
        self.retryable = code in {
            "nvidia_timeout",
            "nvidia_overloaded",
            "nvidia_invalid_json",
            "nvidia_schema_invalid",
            "nvidia_empty_content",
        }

    @staticmethod
    def from_status(message: str, status_code: int) -> "NvidiaProviderError":
        if status_code in {401, 403}:
            return NvidiaProviderError(message, "nvidia_auth_failed")
        if status_code in TRANSIENT_STATUSES:
            # The hosted endpoint intermittently reports worker exhaustion
            # under light concurrency; these calls are worth retrying.
            return NvidiaProviderError(message, "nvidia_overloaded")
        return NvidiaProviderError(message, "nvidia_http_error")


class NvidiaLLMProvider:
    """OpenAI-compatible NVIDIA hosted inference adapter."""

    def __init__(self, settings: Settings, client: Any | None = None) -> None:
        if client is None and not settings.nvidia_api_key:
            raise ValueError("NVIDIA_API_KEY is required when the NVIDIA provider is enabled.")
        self.settings = settings
        self.client = client

    async def generate_structured(
        self,
        system_prompt: str,
        user_content: str,
        output_model: type[BaseModel],
        *,
        max_attempts: int | None = None,
    ) -> ProviderResponse[BaseModel]:
        last_error: NvidiaProviderError | None = None
        attempt_limit = max(1, max_attempts or self.settings.nvidia_max_retries + 1)
        for attempt in range(attempt_limit):
            try:
                payload = await self._request(system_prompt, user_content, output_model, attempt > 0)
                parsed = self._parse_payload(payload, output_model)
                return ProviderResponse(
                    status="available",
                    provider="nvidia",
                    value=parsed,
                    attempts=attempt + 1,
                    usage=self._usage(payload),
                )
            except NvidiaProviderError as error:
                last_error = error
                if not error.retryable:
                    break
                if attempt + 1 < attempt_limit:
                    await asyncio.sleep(BACKOFF_SECONDS[min(attempt, len(BACKOFF_SECONDS) - 1)])

        assert last_error is not None
        return ProviderResponse(
            status="failed",
            provider="nvidia",
            value=None,
            warning=str(last_error),
            error_code=last_error.code,
            attempts=attempt_limit,
        )

    async def _request(
        self, system_prompt: str, user_content: str, output_model: type[BaseModel], retry: bool
    ) -> dict[str, Any]:
        instructions = (
            "\nReturn only valid JSON matching the following JSON Schema. "
            "Do not include Markdown fences, commentary, or any text outside the JSON.\n"
            + json.dumps(output_model.model_json_schema())
        )
        suffix = " Return only valid JSON matching the requested schema." if retry else ""
        request = {
            "model": self.settings.nvidia_model,
            "messages": [
                {"role": "system", "content": system_prompt + instructions + suffix},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0,
            "max_tokens": STRUCTURED_MAX_TOKENS,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self.settings.nvidia_api_key or ''}",
            "Content-Type": "application/json",
        }
        try:
            if self.client is not None:
                response = await self.client.post(
                    f"{self.settings.nvidia_base_url}/chat/completions",
                    headers=headers,
                    json=request,
                )
            else:
                async with httpx.AsyncClient(timeout=self.settings.nvidia_timeout_seconds) as client:
                    response = await client.post(
                        f"{self.settings.nvidia_base_url}/chat/completions",
                        headers=headers,
                        json=request,
                    )
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as error:
            raise NvidiaProviderError("NVIDIA inference timed out.", "nvidia_timeout") from error
        except httpx.HTTPStatusError as error:
            raise NvidiaProviderError.from_status(
                "NVIDIA inference request failed.", error.response.status_code
            ) from error
        except (httpx.HTTPError, ValueError) as error:
            raise NvidiaProviderError("NVIDIA inference request failed.", "nvidia_request_failed") from error
        if not isinstance(data, dict):
            raise NvidiaProviderError("NVIDIA returned an invalid response.", "nvidia_invalid_response")
        return data

    async def generate_text(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
    ) -> ProviderResponse[str]:
        """Generate a plain-text chat reply with the same retry policy."""
        validated: list[dict[str, str]] = []
        for item in messages:
            role = item.get("role")
            content = item.get("content")
            if role not in {"user", "assistant", "system"} or not isinstance(content, str):
                return ProviderResponse(
                    status="failed",
                    provider="nvidia",
                    value=None,
                    warning="Invalid chat message.",
                    error_code="nvidia_invalid_request",
                    attempts=0,
                )
            validated.append({"role": role, "content": content})

        last_error: NvidiaProviderError | None = None
        attempt_limit = max(1, self.settings.nvidia_max_retries + 1)
        for attempt in range(attempt_limit):
            try:
                payload = await self._request_text(
                    system_prompt,
                    validated,
                    max_tokens or getattr(self.settings, "chat_max_tokens", CHAT_MAX_TOKENS),
                    attempt > 0,
                )
                text = self._parse_text(payload)
                return ProviderResponse(
                    status="available",
                    provider="nvidia",
                    value=text,
                    attempts=attempt + 1,
                    usage=self._usage(payload),
                )
            except NvidiaProviderError as error:
                last_error = error
                if not error.retryable:
                    break
                if attempt + 1 < attempt_limit:
                    await asyncio.sleep(BACKOFF_SECONDS[min(attempt, len(BACKOFF_SECONDS) - 1)])

        assert last_error is not None
        return ProviderResponse(
            status="failed",
            provider="nvidia",
            value=None,
            warning=str(last_error),
            error_code=last_error.code,
            attempts=attempt_limit,
        )

    async def _request_text(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        max_tokens: int,
        retry: bool,
    ) -> dict[str, Any]:
        suffix = " Respond with plain text only." if retry else ""
        request = {
            "model": self.settings.nvidia_model,
            "messages": [{"role": "system", "content": system_prompt + suffix}, *messages],
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }
        headers = {
            "Authorization": f"Bearer {self.settings.nvidia_api_key or ''}",
            "Content-Type": "application/json",
        }
        try:
            if self.client is not None:
                response = await self.client.post(
                    f"{self.settings.nvidia_base_url}/chat/completions",
                    headers=headers,
                    json=request,
                )
            else:
                async with httpx.AsyncClient(timeout=self.settings.nvidia_timeout_seconds) as client:
                    response = await client.post(
                        f"{self.settings.nvidia_base_url}/chat/completions",
                        headers=headers,
                        json=request,
                    )
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as error:
            raise NvidiaProviderError("NVIDIA inference timed out.", "nvidia_timeout") from error
        except httpx.HTTPStatusError as error:
            raise NvidiaProviderError.from_status(
                "NVIDIA inference request failed.", error.response.status_code
            ) from error
        except (httpx.HTTPError, ValueError) as error:
            raise NvidiaProviderError("NVIDIA inference request failed.", "nvidia_request_failed") from error
        if not isinstance(data, dict):
            raise NvidiaProviderError("NVIDIA returned an invalid response.", "nvidia_invalid_response")
        return data

    @staticmethod
    def _parse_text(payload: dict[str, Any]) -> str:
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise NvidiaProviderError("NVIDIA returned no model content.", "nvidia_invalid_response") from error
        if not isinstance(content, str):
            raise NvidiaProviderError("NVIDIA returned non-text model content.", "nvidia_invalid_response")
        if not content.strip():
            raise NvidiaProviderError("NVIDIA returned empty model content.", "nvidia_empty_content")
        return content.strip()

    @staticmethod
    def _parse_payload(payload: dict[str, Any], output_model: type[BaseModel]) -> BaseModel:
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise NvidiaProviderError("NVIDIA returned no model content.", "nvidia_invalid_response") from error
        if not isinstance(content, str):
            raise NvidiaProviderError("NVIDIA returned non-text model content.", "nvidia_invalid_response")
        try:
            decoded = json.loads(content)
        except json.JSONDecodeError as error:
            raise NvidiaProviderError("NVIDIA returned invalid JSON.", "nvidia_invalid_json") from error
        try:
            return output_model.model_validate(decoded)
        except ValidationError as error:
            raise NvidiaProviderError("NVIDIA returned JSON that did not match the required schema.", "nvidia_schema_invalid") from error

    @staticmethod
    def _usage(payload: dict[str, Any]) -> dict[str, int | float] | None:
        usage = payload.get("usage")
        if not isinstance(usage, dict):
            return None
        return {
            key: value
            for key, value in usage.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        }
