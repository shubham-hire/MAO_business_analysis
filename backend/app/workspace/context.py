"""Bounded memory context for conversational turns.

Milestone 1 provides two memory layers: the saved product profile (project
memory) and a rolling summary plus the most recent turns (conversation memory).
Research memory is explicitly reported as not linked yet rather than invented.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.workspace.schemas import Conversation, Message, ProductProfile, Project

MAX_RECENT_MESSAGES = 8
MAX_CONTEXT_CHARS = 4000
MAX_SUMMARY_CHARS = 1200
MESSAGE_TRUNCATION_MARK = "…"


@dataclass(frozen=True)
class ConversationContext:
    project: Project
    summary: str
    recent_messages: list[Message]
    research_memory: str | None = None


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    if limit <= 1:
        return MESSAGE_TRUNCATION_MARK[:limit]
    return text[: limit - 1].rstrip() + MESSAGE_TRUNCATION_MARK


def select_recent_messages(
    messages: list[Message],
    *,
    limit: int = MAX_RECENT_MESSAGES,
    max_chars: int = MAX_CONTEXT_CHARS,
) -> list[Message]:
    """Keep the newest conversational turns within a character budget."""
    candidates = [message for message in messages if message.role in {"user", "assistant"} and message.content.strip()]
    selected: list[Message] = []
    used = 0
    for message in reversed(candidates[-limit:]):
        remaining = max_chars - used
        if remaining < 24:
            break
        content = _truncate(message.content, remaining)
        selected.append(message.model_copy(update={"content": content}))
        used += len(content)
    selected.reverse()
    return selected


def build_rolling_summary(
    messages: list[Message],
    *,
    keep_recent: int = MAX_RECENT_MESSAGES,
    max_chars: int = MAX_SUMMARY_CHARS,
) -> str:
    """Summarize turns that fell out of the recent window.

    Deterministic and model-free: the summary is a compact list of what the
    user asked and what the assistant answered, trimmed from the oldest lines
    so the newest context survives the character budget.
    """
    older = messages[:-keep_recent] if len(messages) > keep_recent else []
    lines: list[str] = []
    for message in older:
        if message.role not in {"user", "assistant"}:
            continue
        text = " ".join(message.content.split())
        if not text:
            continue
        prefix = "User" if message.role == "user" else "Assistant"
        lines.append(f"- {prefix}: {_truncate(text, 180)}")
    if not lines:
        return ""

    kept: list[str] = []
    used = 0
    for line in reversed(lines):
        cost = len(line) + (1 if kept else 0)
        if used + cost > max_chars:
            break
        kept.append(line)
        used += cost
    kept.reverse()
    return "\n".join(kept)


def build_context(
    project: Project,
    conversation: Conversation,
    messages: list[Message],
    *,
    research_memory: str | None = None,
) -> ConversationContext:
    return ConversationContext(
        project=project,
        summary=conversation.summary,
        recent_messages=select_recent_messages(messages),
        research_memory=research_memory,
    )


def _profile_lines(profile: ProductProfile) -> list[str]:
    lines: list[str] = []
    lines.append(f"- Product name: {profile.product_name or 'Not captured yet'}")
    lines.append(
        f"- Product description: {profile.product_description.strip() or 'Not captured yet'}"
    )
    lines.append(f"- Target customer: {profile.target_customer or 'Not captured yet'}")
    lines.append(f"- Region: {profile.region or 'Not captured yet'}")
    if profile.price_range is not None:
        price = profile.price_range
        lines.append(
            f"- Price range: {price.currency} {price.minimum:g} to {price.maximum:g}"
        )
    else:
        lines.append("- Price range: Not captured yet")
    lines.append(
        "- Competitors: " + (", ".join(profile.competitors) if profile.competitors else "None captured yet")
    )
    if profile.additional_context:
        lines.append(f"- Additional context: {profile.additional_context}")
    return lines


def format_project_memory(project: Project, research_memory: str | None = None) -> str:
    """Render the saved project profile and optional bounded research memory."""
    lines = [f"Project: {project.name}", *_profile_lines(project.product_profile)]
    if research_memory:
        lines.append(research_memory)
    else:
        lines.append("Research memory: No research runs are linked to this project yet.")
    return "\n".join(lines)
