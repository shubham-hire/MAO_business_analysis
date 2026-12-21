from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Protocol, TypeVar

from pydantic import BaseModel

from app.domain.run_snapshot import RunSnapshot
from app.schemas import SourceSnapshot


T = TypeVar("T")


@dataclass
class ProviderResponse(Generic[T]):
    status: str
    provider: str
    value: T | None
    warning: str | None = None
    error_code: str | None = None
    attempts: int = 1
    usage: dict[str, int | float] | None = None


class SourceProvider(Protocol):
    async def collect(self, run: RunSnapshot, stage: str) -> ProviderResponse[list[SourceSnapshot]]:
        ...


class LLMProvider(Protocol):
    async def generate_structured(
        self,
        system_prompt: str,
        user_content: str,
        output_model: type[BaseModel],
        *,
        max_attempts: int | None = None,
    ) -> ProviderResponse[BaseModel]:
        ...


class ChatCompletionProvider(Protocol):
    """Plain-text chat completion used by the conversational workspace."""

    async def generate_text(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
    ) -> ProviderResponse[str]:
        ...
