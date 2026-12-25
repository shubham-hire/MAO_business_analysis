"""Conversational handlers for dashboard edits and persistent agent operations.

LLM proposals are accepted only after strict Pydantic validation, and offline
deterministic rules cover clear commands. Ambiguous or invalid requests never
mutate state and return an explicit honest notice.
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

from app.agent_builder.execution_schemas import AgentExecutionSummary
from app.agent_builder.runtime import AgentExecutionInputError, AgentExecutionManager
from app.agent_builder.schemas import AgentMemoryScope, UserAgentCreate, UserAgentSummary, UserAgentVersionCreate
from app.agent_builder.service import AgentAlreadyExists, AgentNotFound, AgentPolicyError, AgentService, AgentVersionConflict
from app.dashboards.schemas import (
    AddWidgetOp,
    DashboardEditRequest,
    DashboardEditProposal,
    NoteWidget,
    RefreshWidgetOp,
    RemoveWidgetOp,
    RunComparisonWidget,
    SetTitleOp,
)
from app.dashboards.service import (
    DashboardEditError,
    DashboardNoEvidenceRun,
    DashboardNotFound,
    DashboardService,
    DashboardVersionConflict,
)
from app.dashboards.validator import DashboardValidationError, TERMINAL_DASHBOARD_STATUSES
from app.research.registry import AgentRegistry
from app.research.schemas import AgentTemplate
from app.workspace.action_schemas import AgentDraftProposal, AgentEditProposal
from app.workspace.chat import ReplyResult, capability_notice
from app.workspace.schemas import ConversationIntent, DashboardChange

_logger = logging.getLogger(__name__)

_DASHBOARD_CREATE = re.compile(r"\b(?:create|build|make|generate|start|set\s+up)\b[^.?!]{0,30}\bdashboard\b", re.IGNORECASE)
_DASHBOARD_RESTORE_VERSION = re.compile(r"\b(?:restore|rollback|revert)\b[^.?!]{0,30}\b(?:version|v)\s*(\d+)", re.IGNORECASE)
_DASHBOARD_UNDO = re.compile(r"\bundo\b[^.?!]{0,20}\bdashboard\b|\bdashboard\b[^.?!]{0,20}\bundo\b", re.IGNORECASE)
_DASHBOARD_RENAME = re.compile(r"\b(?:rename|retitle)\b[^.?!]{0,20}\bdashboard\b[^.?!]{0,20}\bto\s+['\"]?(.+?)['\"]?\s*$", re.IGNORECASE)
_DASHBOARD_ADD_NOTE = re.compile(r"\badd\b[^.?!]{0,20}\bnote\b[^.?!]{0,20}\b(?:saying|that says|:)\s*['\"]?(.+?)['\"]?\s*$", re.IGNORECASE)
_DASHBOARD_REFRESH = re.compile(r"\brefresh\b[^.?!]{0,20}\bdashboard\b|\bdashboard\b[^.?!]{0,20}\brefresh\b", re.IGNORECASE)
_DASHBOARD_REMOVE_WIDGET = re.compile(r"\bremove\b[^.?!]{0,20}\bwidget\s+['\"]?([a-z0-9_-]+)", re.IGNORECASE)
_DASHBOARD_PIN_COMPARISON = re.compile(r"\b(?:add|pin|show|include)\b[^.?!]{0,30}\b(?:comparison|compare|diff|delta)\b", re.IGNORECASE)

_AGENT_CREATE_NAMED = re.compile(r"\b(?:named|called)\s+['\"]?([a-z0-9][a-z0-9 _-]{1,59})['\"]?", re.IGNORECASE)
_AGENT_DISABLE = re.compile(r"\bdisable\s+(?:the\s+)?agent\s+['\"]?([a-z0-9][a-z0-9 _-]{1,59})['\"]?", re.IGNORECASE)
_AGENT_ENABLE = re.compile(r"\benable\s+(?:the\s+)?agent\s+['\"]?([a-z0-9][a-z0-9 _-]{1,59})['\"]?", re.IGNORECASE)
_AGENT_RENAME = re.compile(
    r"\brename\s+(?:the\s+)?agent\s+['\"]?([a-z0-9][a-z0-9 _-]{1,59})['\"]?\s+to\s+['\"]?(.+?)['\"]?\s*$",
    re.IGNORECASE,
)
_AGENT_ADD_FOCUS = re.compile(
    r"\badd\s+focus\s+['\"]?(.+?)['\"]?\s+to\s+(?:the\s+)?agent\s+['\"]?([a-z0-9][a-z0-9 _-]{1,59})['\"]?",
    re.IGNORECASE,
)
_AGENT_EXECUTE = re.compile(
    r"\b(?:run|execute|trigger|launch|invoke|start)\s+(?:the\s+|my\s+)?(?:agent\s+)?['\"]?([a-z0-9][a-z0-9 _-]{1,59})['\"]?",
    re.IGNORECASE,
)

_TEMPLATE_HINTS: tuple[tuple[AgentTemplate, tuple[str, ...]], ...] = (
    (AgentTemplate.MARKET_RESEARCH, ("market", "pricing", "demand", "growth", "statistics")),
    (AgentTemplate.COMPETITOR_RESEARCH, ("competitor", "rival", "landscape")),
    (AgentTemplate.CUSTOMER_VOICE, ("customer", "review", "voice", "feedback")),
    (AgentTemplate.CLAIM_EXTRACTION, ("claim",)),
    (AgentTemplate.EVIDENCE_VERIFICATION, ("evidence", "verif")),
    (AgentTemplate.FEASIBILITY_ASSESSMENT, ("feasibility", "assess")),
    (AgentTemplate.REPORT_GENERATION, ("report",)),
)


@dataclass(frozen=True)
class ActionServices:
    dashboard_service: DashboardService | None = None
    agent_service: AgentService | None = None
    agent_execution_manager: AgentExecutionManager | None = None
    background_tasks: object | None = None
    dispatcher: object | None = None


@dataclass
class ActionResult:
    reply: ReplyResult
    dashboard: DashboardChange | None = None
    agent: UserAgentSummary | None = None
    agent_execution: AgentExecutionSummary | None = None


def _system(text: str) -> ActionResult:
    return ActionResult(reply=ReplyResult(content=text, provider="system"))


def _notice(intent: ConversationIntent) -> ActionResult:
    return ActionResult(reply=ReplyResult(content=capability_notice(intent), provider="system"))


async def _structured(model: type[BaseModel], system_prompt: str, message: str, llm_provider: object | None):
    generator = getattr(llm_provider, "generate_structured", None)
    if not callable(generator):
        return None
    try:
        response = await generator(system_prompt, message[:2000], model, max_attempts=1)
        if getattr(response, "status", None) != "available":
            return None
        value = getattr(response, "value", None)
        if isinstance(value, model):
            return value
        if value is not None:
            return model.model_validate(value)
    except (ValidationError, TypeError, ValueError) as error:
        _logger.info("Structured %s proposal rejected (%s).", model.__name__, type(error).__name__)
    except Exception as error:
        _logger.warning("Structured %s proposal failed (%s).", model.__name__, type(error).__name__)
    return None


def _bounded(text: str, limit: int = 400) -> str:
    collapsed = " ".join(text.split())
    return collapsed if len(collapsed) <= limit else collapsed[: limit - 1].rstrip() + "…"


def _slugify(value: str, prefix: str = "agent") -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")[:40]
    if not slug or not slug[0].isalpha():
        slug = f"{prefix}_{slug or uuid.uuid4().hex[:6]}"
    return slug


def _unique_key(name: str, existing_keys: set[str]) -> str:
    base = _slugify(name)
    registry = AgentRegistry()
    candidate = base
    suffix = 2
    while registry.get(candidate) is not None or candidate in existing_keys:
        candidate = f"{base[:54]}_{suffix}"
        suffix += 1
    return candidate


# --- Dashboard intents -------------------------------------------------------


def _dashboard_rules(message: str, detail) -> tuple[DashboardEditRequest | None, int | None]:
    text = " ".join(message.split())
    document = detail.current_version.document

    restore = _DASHBOARD_RESTORE_VERSION.search(text)
    if restore:
        return None, int(restore.group(1))
    if _DASHBOARD_UNDO.search(text):
        previous = detail.current_version_number - 1
        return None, previous if previous >= 1 else None

    ops = []
    rename = _DASHBOARD_RENAME.search(text)
    if rename:
        title = rename.group(1).strip().strip("'\"")
        if title:
            ops.append(SetTitleOp(title=title[:160]))

    add_note = _DASHBOARD_ADD_NOTE.search(text)
    if add_note and document.sections:
        note_text = add_note.group(1).strip().strip("'\"")[:1000]
        if note_text:
            used = {
                widget.id
                for section in document.sections
                for widget in section.widgets
            }
            index = 1
            while f"chat_note_{index}" in used:
                index += 1
            ops.append(AddWidgetOp(
                section_id=document.sections[0].id,
                widget=NoteWidget(
                    id=f"chat_note_{index}",
                    title="Chat note",
                    text=note_text,
                    attribution="user",
                ),
            ))

    remove = _DASHBOARD_REMOVE_WIDGET.search(text)
    if remove:
        widget_id = remove.group(1)
        for section in document.sections:
            if any(widget.id == widget_id for widget in section.widgets):
                ops.append(RemoveWidgetOp(section_id=section.id, widget_id=widget_id))
                break

    if _DASHBOARD_REFRESH.search(text):
        for section in document.sections:
            for widget in section.widgets:
                if getattr(widget, "run_id", None) is not None:
                    ops.append(RefreshWidgetOp(section_id=section.id, widget_id=widget.id))
                    break
            if ops:
                break

    if not ops:
        return None, None
    return DashboardEditRequest(
        summary="Dashboard updated from chat.",
        ops=ops[:12],
        base_version_number=detail.current_version_number,
    ), None


async def _pin_comparison_request(
    service: DashboardService,
    project_id: str,
    user_id: str,
    detail,
) -> tuple[DashboardEditRequest | None, str | None]:
    document = detail.current_version.document
    if not document.sections:
        return None, "No dashboard section is available to hold the comparison widget."
    runs = [
        run for run in await service.run_service.list_runs(user_id, project_id)
        if run.status in TERMINAL_DASHBOARD_STATUSES
    ]
    if len(runs) < 2:
        return None, (
            "At least two completed or partial research runs are required to pin a comparison "
            "to the dashboard."
        )
    target, base = runs[0], runs[1]
    used = {widget.id for section in document.sections for widget in section.widgets}
    index = 1
    while f"comparison_{index}" in used:
        index += 1
    return (
        DashboardEditRequest(
            summary=f"Pinned comparison ({base.id} vs {target.id}).",
            ops=[
                AddWidgetOp(
                    section_id=document.sections[0].id,
                    widget=RunComparisonWidget(
                        id=f"comparison_{index}",
                        title="Run comparison",
                        base_run_id=base.id,
                        run_id=target.id,
                    ),
                )
            ],
            base_version_number=detail.current_version_number,
        ),
        None,
    )


async def handle_dashboard_modification(
    message: str,
    project_id: str,
    user_id: str,
    services: ActionServices,
    llm_provider: object | None,
) -> ActionResult:
    service = services.dashboard_service
    if service is None:
        return _notice(ConversationIntent.DASHBOARD_MODIFICATION)
    text = " ".join(message.split())
    try:
        current = await service.get_dashboard(project_id, user_id)
    except DashboardNotFound:
        if _DASHBOARD_CREATE.search(text):
            try:
                created = await service.create_dashboard(project_id, user_id)
            except DashboardNoEvidenceRun as error:
                return _system(str(error))
            return ActionResult(
                reply=ReplyResult(
                    content=(
                        f"I created the project dashboard (v1) from your latest completed research run with "
                        f"{len(created.current_version.view.sections)} sections. Ask me to add a note, rename it, "
                        "refresh evidence or restore an earlier version."
                    ),
                    provider="system",
                ),
                dashboard=DashboardChange(
                    dashboard_id=created.id,
                    version_number=created.current_version_number,
                    action="created",
                ),
            )
        return _system(
            "No dashboard is linked to this project yet. Ask me to create a dashboard from your latest "
            "completed research run, or open the Dashboards tab."
        )

    if _DASHBOARD_CREATE.search(text):
        return _system(
            f"A dashboard already exists at version {current.current_version_number}. "
            "Ask me to edit, refresh or restore a specific version instead."
        )

    edit_request: DashboardEditRequest | None = None
    rollback_version: int | None = None

    proposal = await _structured(
        DashboardEditProposal,
        "Propose bounded ops to edit this project dashboard. Return JSON matching the schema. "
        "Use only section and widget IDs present in the document and verified claim/run IDs; "
        "never invent claims, evidence, URLs or executable code. "
        f"CURRENT VERSION: {current.current_version_number}\n"
        f"DOCUMENT: {current.current_version.document.model_dump_json()[:4000]}",
        message,
        llm_provider,
    )
    if proposal is not None:
        edit_request = DashboardEditRequest(
            **proposal.model_dump(),
            base_version_number=current.current_version_number,
        )
    elif _DASHBOARD_PIN_COMPARISON.search(text):
        edit_request, pin_error = await _pin_comparison_request(service, project_id, user_id, current)
        if pin_error is not None:
            return _system(pin_error)
    else:
        edit_request, rollback_version = _dashboard_rules(message, current)

    try:
        if rollback_version is not None:
            if rollback_version < 1 or rollback_version >= current.current_version_number:
                return _system(
                    f"No earlier dashboard version {rollback_version} can be restored; "
                    f"current version is {current.current_version_number}."
                )
            updated = await service.rollback(project_id, user_id, rollback_version, actor="chat")
            action = "restored"
            summary = f"Restored version {rollback_version}."
        elif edit_request is not None:
            updated = await service.apply_edits(project_id, user_id, edit_request, actor="chat")
            action = "edited"
            summary = updated.current_version.summary
        else:
            return _system(
                "I didn't make a dashboard change because I could not map that request to a validated edit. "
                "Try 'add a note saying ...', 'rename the dashboard to ...', 'refresh dashboard', "
                "'remove widget <id>' or 'restore version <n>'."
            )
    except (DashboardVersionConflict, DashboardEditError, DashboardValidationError, DashboardNotFound) as error:
        return _system(f"No dashboard change was made: {error}")

    if updated.current_version_number == current.current_version_number:
        return _system("The dashboard is already up to date; no new version was needed.")
    return ActionResult(
        reply=ReplyResult(
            content=f"I updated the dashboard to version {updated.current_version_number}: {_bounded(summary)}. "
            "Every displayed figure remains linked to verified research evidence.",
            provider="system",
        ),
        dashboard=DashboardChange(
            dashboard_id=updated.id,
            version_number=updated.current_version_number,
            action=action,
        ),
    )


# --- Agent intents -----------------------------------------------------------


async def _find_agent(service: AgentService, project_id: str, user_id: str, phrase: str):
    agents = await service.list_agents(project_id, user_id)
    clean = phrase.strip().strip("'\" .").lower()
    clean = re.sub(r"^(?:the|my|our|new|registered|persistent)\s+", "", clean)
    clean = re.sub(r"\s+agent$", "", clean).strip()
    if not clean:
        return None, "none"
    exact = [item for item in agents if item.key == clean or item.name.strip().lower() == clean]
    if len(exact) == 1:
        return exact[0], "ok"
    if len(exact) > 1:
        return None, "ambiguous"
    partial = [item for item in agents if clean in item.key or clean in item.name.strip().lower()]
    if len(partial) == 1:
        return partial[0], "ok"
    if len(partial) > 1:
        return None, "ambiguous"
    return None, "none"


def _template_from_text(text: str) -> AgentTemplate | None:
    lowered = text.lower()
    for template, hints in _TEMPLATE_HINTS:
        if any(hint in lowered for hint in hints):
            return template
    return None


async def _create_agent_from_rules(
    message: str,
    project_id: str,
    user_id: str,
    service: AgentService,
) -> UserAgentCreate | None:
    text = " ".join(message.split())
    named = _AGENT_CREATE_NAMED.search(text)
    if named is None:
        return None
    template = _template_from_text(text)
    if template is None:
        return None
    name = named.group(1).strip().strip("'\"")
    if len(name) < 2:
        return None
    builtin = next(item for item in AgentRegistry().list() if item.template == template)
    existing_keys = {item.key for item in await service.list_agents(project_id, user_id)}
    return UserAgentCreate(
        key=_unique_key(name, existing_keys),
        name=name[:160],
        description=f"User-created {template.value.replace('_', ' ')} agent.",
        template=template,
        capabilities=list(builtin.capabilities[:8]),
        permissions=list(builtin.permissions),
        default_budget=builtin.default_budget,
        max_budget=builtin.max_budget,
        max_retries=0,
        memory_scope=AgentMemoryScope.TASK,
        enabled=True,
        change_summary="Created from chat.",
    )


async def handle_agent_creation(
    message: str,
    project_id: str,
    user_id: str,
    services: ActionServices,
    llm_provider: object | None,
) -> ActionResult:
    service = services.agent_service
    if service is None:
        return _notice(ConversationIntent.AGENT_CREATION)

    proposal = await _structured(
        AgentDraftProposal,
        "Propose one persistent user agent using a vetted built-in template. Return JSON matching the schema. "
        "Never invent code, tools, credentials or permissions beyond the template's allowlist. "
        f"REGISTRY: {[definition.model_dump(mode='json') for definition in AgentRegistry().list()]}",
        message,
        llm_provider,
    )
    if proposal is not None:
        payload = UserAgentCreate(
            **proposal.config.model_dump(),
            change_summary=proposal.change_summary or "Created from chat.",
        )
    else:
        payload = await _create_agent_from_rules(message, project_id, user_id, service)
        if payload is None:
            return _system(
                "No agent was created. To create one from chat, specify a name and a vetted template, "
                "for example: 'Create a market research agent called Pricing Scout'. "
                "You can also use the Agents tab for full configuration."
            )

    try:
        detail = await service.create_agent(project_id, user_id, payload)
    except (AgentAlreadyExists, AgentPolicyError, ValueError) as error:
        return _system(f"No agent was created: {error}")
    return ActionResult(
        reply=ReplyResult(
            content=(
                f"I created agent '{detail.key}' (v1) using the {detail.template.value} template with "
                f"{len(detail.permissions)} vetted permissions. Run it by name when you're ready."
            ),
            provider="system",
        ),
        agent=_summary_without_history(detail),
    )


async def handle_agent_modification(
    message: str,
    project_id: str,
    user_id: str,
    services: ActionServices,
    llm_provider: object | None,
) -> ActionResult:
    service = services.agent_service
    if service is None:
        return _notice(ConversationIntent.AGENT_MODIFICATION)
    text = " ".join(message.split())
    rename = _AGENT_RENAME.search(text)
    disable = _AGENT_DISABLE.search(text)
    enable = _AGENT_ENABLE.search(text)
    focus = _AGENT_ADD_FOCUS.search(text)

    phrase = None
    if rename:
        phrase = rename.group(1)
    elif disable:
        phrase = disable.group(1)
    elif enable:
        phrase = enable.group(1)
    elif focus:
        phrase = focus.group(2)

    agents = await service.list_agents(project_id, user_id)
    if phrase is not None or not agents:
        target, status = await _find_agent(service, project_id, user_id, phrase or "")
        if status != "ok" or target is None:
            return _system(
                "No agent was changed because I could not identify a unique agent. "
                "Use the exact agent key or name, for example 'disable agent pricing_scout'."
            )
        detail = await service.get_agent(project_id, user_id, target.key)
        config = detail.current_version.config
        if rename:
            config = config.model_copy(update={"name": rename.group(2).strip()[:160]})
            summary = "Renamed from chat."
        elif disable:
            config = config.model_copy(update={"enabled": False})
            summary = "Disabled from chat."
        elif enable:
            config = config.model_copy(update={"enabled": True})
            summary = "Enabled from chat."
        elif focus:
            terms = list(config.focus_terms)
            term = " ".join(focus.group(1).strip().split())[:60]
            if term and term not in terms and len(terms) < 8:
                terms.append(term)
            config = config.model_copy(update={"focus_terms": terms})
            summary = f"Added focus: {term}."
        else:
            return _system("No agent was changed; specify a rename, enable, disable or focus change.")
        try:
            updated = await service.create_version(
                project_id,
                user_id,
                target.key,
                UserAgentVersionCreate(
                    config=config,
                    base_version_number=detail.current_version_number,
                    change_summary=summary,
                ),
            )
        except (AgentVersionConflict, AgentPolicyError) as error:
            return _system(f"No agent was changed: {error}")
        return ActionResult(
            reply=ReplyResult(
                content=f"Updated agent '{updated.key}' to version {updated.current_version_number}: {summary}",
                provider="system",
            ),
            agent=_summary_without_history(updated),
        )

    proposal = await _structured(
        AgentEditProposal,
        "Propose a new version of an existing user agent. Return JSON matching the schema. "
        "Preserve the agent key and stay within registry permissions and budgets. "
        f"AGENTS: {[item.model_dump(mode='json') for item in agents]}",
        message,
        llm_provider,
    )
    if proposal is None:
        return _system(
            "No agent was changed because that edit did not match a validated command. "
            "Try 'rename agent <key> to <name>', 'disable agent <key>', 'enable agent <key>' "
            "or 'add focus <term> to agent <key>'."
        )
    target, status = await _find_agent(service, project_id, user_id, proposal.config.key)
    if status != "ok" or target is None:
        return _system("No agent was changed because the proposed agent key was not found.")
    try:
        updated = await service.create_version(
            project_id,
            user_id,
            target.key,
            UserAgentVersionCreate(
                config=proposal.config.model_copy(update={"key": target.key}),
                base_version_number=proposal.base_version_number,
                change_summary=proposal.change_summary or "Updated from chat.",
            ),
        )
    except (AgentVersionConflict, AgentPolicyError) as error:
        return _system(f"No agent was changed: {error}")
    return ActionResult(
        reply=ReplyResult(
            content=f"Updated agent '{updated.key}' to version {updated.current_version_number}: {_bounded(updated.current_version.summary)}.",
            provider="system",
        ),
        agent=_summary_without_history(updated),
    )


def _summary_without_history(detail):
    """Return the summary portion of a UserAgentDetail for chat responses."""
    from app.agent_builder.schemas import UserAgentSummary

    return UserAgentSummary.model_validate(detail.model_dump(exclude={"current_version", "versions"}))


async def handle_agent_execution(
    message: str,
    project_id: str,
    user_id: str,
    services: ActionServices,
) -> ActionResult:
    manager = services.agent_execution_manager
    if manager is None or services.agent_service is None:
        return _notice(ConversationIntent.AGENT_EXECUTION)
    text = " ".join(message.split())
    match = _AGENT_EXECUTE.search(text)
    phrase = match.group(1) if match else text
    target, status = await _find_agent(services.agent_service, project_id, user_id, phrase)
    if status == "ambiguous":
        return _system("I found more than one matching agent; use the exact agent key to execute it.")
    if status != "ok" or target is None:
        return _system(
            "I could not find a unique persistent agent to run. Create one first or use its exact key, "
            "for example 'run agent pricing_scout'."
        )
    try:
        execution = await manager.create_execution(project_id, user_id, target.key)
    except (AgentNotFound, AgentPolicyError, AgentExecutionInputError) as error:
        return _system(f"I could not execute agent '{target.key}': {error}")
    dispatcher = getattr(services, "dispatcher", None)
    if dispatcher is not None and getattr(dispatcher, "enabled", False):
        await dispatcher.enqueue_agent_execution(execution.id, user_id, project_id=project_id)
    else:
        background_tasks = getattr(services, "background_tasks", None)
        if background_tasks is not None and hasattr(background_tasks, "add_task"):
            background_tasks.add_task(manager.execute, execution.id, project_id, user_id)
        else:
            manager.enqueue(execution.id, project_id, user_id)
    return ActionResult(
        reply=ReplyResult(
            content=(
                f"I queued agent '{target.key}' v{target.current_version_number} for execution "
                f"({execution.id}). Progress and persisted results appear in the Agents tab."
            ),
            provider="system",
        ),
        agent_execution=execution,
    )


async def handle_agent_registry_query(
    project_id: str,
    user_id: str,
    services: ActionServices,
) -> ActionResult:
    if services.agent_service is None:
        return _notice(ConversationIntent.AGENT_REGISTRY_QUERY)
    builtins = AgentRegistry().list()
    user_agents = await services.agent_service.list_agents(project_id, user_id)
    lines = ["Built-in agents: " + ", ".join(
        f"{item.key} ({item.template.value})" for item in builtins
    )]
    if user_agents:
        lines.append("Your agents: " + ", ".join(
            f"{item.key} v{item.current_version_number} ({item.template.value}, "
            f"{'enabled' if item.enabled else 'disabled'})"
            for item in user_agents
        ))
    else:
        lines.append("Your agents: none created yet.")
    return _system(_bounded("\n".join(lines), 1600))


async def handle_m3_intent(
    intent: ConversationIntent,
    message: str,
    project_id: str,
    user_id: str,
    services: ActionServices,
    llm_provider: object | None = None,
) -> ActionResult:
    if intent == ConversationIntent.DASHBOARD_MODIFICATION:
        return await handle_dashboard_modification(message, project_id, user_id, services, llm_provider)
    if intent == ConversationIntent.AGENT_CREATION:
        return await handle_agent_creation(message, project_id, user_id, services, llm_provider)
    if intent == ConversationIntent.AGENT_MODIFICATION:
        return await handle_agent_modification(message, project_id, user_id, services, llm_provider)
    if intent == ConversationIntent.AGENT_EXECUTION:
        return await handle_agent_execution(message, project_id, user_id, services)
    if intent == ConversationIntent.AGENT_REGISTRY_QUERY:
        return await handle_agent_registry_query(project_id, user_id, services)
    raise ValueError(f"Unsupported M3 intent: {intent}")


__all__ = ["ActionResult", "ActionServices", "handle_m3_intent"]
