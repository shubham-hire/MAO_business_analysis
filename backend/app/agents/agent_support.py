"""Shared machinery for bounded research agents.

`ResearchAgentBase` owns the parts of the agent loop that do not depend on the
research domain: LLM calls against the budget ledger, source collection with
deadline handling, and usage/warning bookkeeping. Domain agents (market,
competitor, customer voice) implement their own prompts, coverage dimensions
and result rules on top of it.
"""

from __future__ import annotations

import asyncio
from typing import Any

from pydantic import BaseModel

from app.agents.contracts import AgentBudgetLedger, AgentContext
from app.orchestration.stages import collect_sources
from app.providers.protocols import ProviderResponse
from app.schemas import RunWarning, SourceSnapshot


class ResearchAgentBase:
    name: str

    async def _call_llm(
        self,
        context: AgentContext,
        system_prompt: str,
        user_content: str,
        output_model: type[BaseModel],
        ledger: AgentBudgetLedger,
    ) -> ProviderResponse[Any]:
        if context.llm_provider is None or ledger.remaining_model_calls <= 0:
            raise RuntimeError("model call budget exhausted")
        response = await self._with_deadline(
            context.llm_provider.generate_structured(
                system_prompt,
                user_content,
                output_model,
                max_attempts=ledger.remaining_model_calls,
            ),
            ledger,
        )
        ledger.record_model_calls(response.attempts)
        return response

    async def _collect(
        self,
        context: AgentContext,
        queries: list[str],
        ledger: AgentBudgetLedger,
    ) -> ProviderResponse[list[SourceSnapshot]]:
        provider: Any = context.source_provider
        collect_queries = getattr(provider, "collect_queries", None)
        if collect_queries is not None:
            return await self._with_deadline(
                collect_queries(
                    context.run,
                    self.name,
                    queries,
                    max_queries=ledger.remaining_queries,
                    max_sources=ledger.remaining_sources,
                    deadline=ledger.deadline,
                ),
                ledger,
            )
        stage = await self._with_deadline(collect_sources(context.run, self.name, provider), ledger)
        return ProviderResponse(
            status="available" if stage.state == "completed" else "partial",
            provider=stage.provider or "source",
            value=stage.sources,
            warning=stage.warning,
            error_code=stage.error_code,
        )

    @staticmethod
    async def _with_deadline(awaitable: Any, ledger: AgentBudgetLedger) -> Any:
        remaining = ledger.remaining_seconds
        if remaining <= 0:
            raise asyncio.TimeoutError
        return await asyncio.wait_for(awaitable, timeout=remaining)

    @staticmethod
    def _merge_usage(target: dict[str, int | float], values: dict[str, int | float]) -> None:
        for key, value in values.items():
            target[key] = target.get(key, 0) + value

    @staticmethod
    def _unique_warnings(warnings: list[RunWarning]) -> list[RunWarning]:
        unique: list[RunWarning] = []
        seen: set[tuple[str | None, str | None, str]] = set()
        for warning in warnings:
            key = (warning.stage, warning.source, warning.message)
            if key not in seen:
                seen.add(key)
                unique.append(warning)
        return unique
