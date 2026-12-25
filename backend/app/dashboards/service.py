"""Tenant-scoped dashboard creation, transactional partial edits and rollback."""

from __future__ import annotations

import asyncio
import re
import uuid
from datetime import datetime, timezone

from app.audit.emitter import AuditEmitter
from app.dashboards.builder import default_dashboard_document
from app.dashboards.repository import DashboardRepository, DashboardState
from app.dashboards.schemas import (
    AddSectionOp,
    AddWidgetOp,
    DashboardDetail,
    DashboardDocument,
    DashboardEditOp,
    DashboardEditRequest,
    DashboardSection,
    DashboardVersion,
    DashboardWidget,
    MoveWidgetOp,
    RefreshWidgetOp,
    RemoveSectionOp,
    RemoveWidgetOp,
    ReorderSectionsOp,
    SetTitleOp,
    UpdateWidgetOp,
)
from app.dashboards.validator import (
    DashboardBindingError,
    DashboardValidationError,
    TERMINAL_DASHBOARD_STATUSES,
    resolve_dashboard,
)
from app.domain.run_service import MissingRun, RunService
from app.workspace.service import WorkspaceService


class DashboardNotFound(Exception):
    pass


class DashboardAlreadyExists(Exception):
    pass


class DashboardVersionConflict(Exception):
    pass


class DashboardNoEvidenceRun(Exception):
    pass


class DashboardEditError(Exception):
    """An edit operation cannot be applied to the current dashboard."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _snake_key(key: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", key).lower()


def _find_widget(document: DashboardDocument, section_id: str, widget_id: str) -> tuple[DashboardSection, int, DashboardWidget]:
    for section in document.sections:
        if section.id == section_id:
            for index, widget in enumerate(section.widgets):
                if widget.id == widget_id:
                    return section, index, widget
    raise DashboardEditError(f"Widget '{widget_id}' was not found in section '{section_id}'.")


def _all_widget_ids(document: DashboardDocument) -> set[str]:
    return {widget.id for section in document.sections for widget in section.widgets}


def _bound_run_ids(document: DashboardDocument) -> set[str]:
    ids: set[str] = set()
    for section in document.sections:
        for widget in section.widgets:
            run_id = getattr(widget, "run_id", None)
            if run_id is not None:
                ids.add(run_id)
            base_run_id = getattr(widget, "base_run_id", None)
            if base_run_id is not None:
                ids.add(base_run_id)
    return ids


def _apply_edit(document: DashboardDocument, ops: list[DashboardEditOp]) -> DashboardDocument:
    """Apply operations to a deep copy; the final document validator is the gate."""
    updated = document.model_copy(deep=True)
    for op in ops:
        if isinstance(op, SetTitleOp):
            updated.title = op.title

        elif isinstance(op, AddSectionOp):
            if any(section.id == op.section.id for section in updated.sections):
                raise DashboardEditError(f"Section '{op.section.id}' already exists.")
            updated.sections.append(op.section.model_copy(deep=True))

        elif isinstance(op, RemoveSectionOp):
            if len(updated.sections) <= 1:
                raise DashboardEditError("A dashboard must keep at least one section.")
            before = len(updated.sections)
            updated.sections = [section for section in updated.sections if section.id != op.section_id]
            if len(updated.sections) == before:
                raise DashboardEditError(f"Section '{op.section_id}' was not found.")

        elif isinstance(op, ReorderSectionsOp):
            current = [section.id for section in updated.sections]
            if sorted(op.section_ids) != sorted(current):
                raise DashboardEditError("Reorder must list every existing section exactly once.")
            by_id = {section.id: section for section in updated.sections}
            updated.sections = [by_id[section_id] for section_id in op.section_ids]

        elif isinstance(op, AddWidgetOp):
            section = next((item for item in updated.sections if item.id == op.section_id), None)
            if section is None:
                raise DashboardEditError(f"Section '{op.section_id}' was not found.")
            if op.widget.id in _all_widget_ids(updated):
                raise DashboardEditError(f"Widget '{op.widget.id}' already exists.")
            section.widgets.append(op.widget.model_copy(deep=True))

        elif isinstance(op, RemoveWidgetOp):
            section, index, _widget = _find_widget(updated, op.section_id, op.widget_id)
            if len(section.widgets) <= 1:
                raise DashboardEditError("A section must keep at least one widget.")
            section.widgets.pop(index)

        elif isinstance(op, MoveWidgetOp):
            source = next(
                (section for section in updated.sections if any(w.id == op.widget_id for w in section.widgets)),
                None,
            )
            target = next((section for section in updated.sections if section.id == op.to_section_id), None)
            if source is None or target is None:
                raise DashboardEditError("Move requires an existing widget and target section.")
            index = next(i for i, widget in enumerate(source.widgets) if widget.id == op.widget_id)
            widget = source.widgets.pop(index)
            insert_at = len(target.widgets)
            if op.before_widget_id is not None:
                if op.before_widget_id == widget.id:
                    raise DashboardEditError("A widget cannot be placed before itself.")
                matches = [i for i, item in enumerate(target.widgets) if item.id == op.before_widget_id]
                if not matches:
                    raise DashboardEditError(f"Widget '{op.before_widget_id}' was not found in the target section.")
                insert_at = matches[0]
            if source is target and insert_at > index:
                insert_at -= 1
            target.widgets.insert(insert_at, widget)

        elif isinstance(op, UpdateWidgetOp):
            section, index, widget = _find_widget(updated, op.section_id, op.widget_id)
            values = widget.model_dump()
            if op.title is not None:
                values["title"] = op.title
            if op.binding:
                if not isinstance(op.binding, dict):
                    raise DashboardEditError("Widget binding must be an object.")
                allowed = set(type(widget).model_fields) - {"id", "kind"}
                for key, value in op.binding.items():
                    field_name = _snake_key(key)
                    if field_name not in allowed:
                        raise DashboardEditError(f"Unknown widget binding field '{key}'.")
                    values[field_name] = value
            section.widgets[index] = type(widget).model_validate(values)

        elif isinstance(op, RefreshWidgetOp):
            section, index, widget = _find_widget(updated, op.section_id, op.widget_id)
            if not hasattr(widget, "run_id"):
                raise DashboardEditError(f"Widget '{widget.id}' is not bound to a research run.")
            if op.run_id is not None:
                values = {**widget.model_dump(), "run_id": op.run_id}
                section.widgets[index] = type(widget).model_validate(values)

        else:
            raise DashboardEditError(f"Unsupported dashboard edit operation: {type(op).__name__}")

    # Re-validate uniqueness, limits and widget schemas after the full op sequence.
    return DashboardDocument.model_validate(updated.model_dump())


class DashboardService(AuditEmitter):
    def __init__(
        self,
        workspace_service: WorkspaceService,
        run_service: RunService,
        repository: DashboardRepository,
    ) -> None:
        self.workspace_service = workspace_service
        self.run_service = run_service
        self.repository = repository
        self._lock = asyncio.Lock()

    @staticmethod
    def detail(state: DashboardState) -> DashboardDetail:
        current = state.current
        return DashboardDetail(
            id=state.id,
            project_id=state.project_id,
            current_version_number=current.version_number,
            current_version=current,
            versions=state.history(),
            created_at=state.created_at,
            updated_at=state.updated_at,
        )

    async def get_dashboard(self, project_id: str, user_id: str) -> DashboardDetail:
        await self.workspace_service.get_project(project_id, user_id)
        state = await self.repository.get(project_id, user_id)
        if state is None:
            raise DashboardNotFound(project_id)
        return self.detail(state)

    async def get_version(self, project_id: str, user_id: str, version_number: int) -> DashboardVersion:
        await self.workspace_service.get_project(project_id, user_id)
        state = await self.repository.get(project_id, user_id)
        if state is None:
            raise DashboardNotFound(project_id)
        for version in state.versions:
            if version.version_number == version_number:
                return version
        raise DashboardNotFound(f"{project_id} version {version_number}")

    async def _runs_for_document(
        self,
        document: DashboardDocument,
        project_id: str,
        user_id: str,
    ) -> dict:
        runs = {}
        for run_id in sorted(_bound_run_ids(document)):
            try:
                runs[run_id] = await self.run_service.get_run(run_id, user_id, project_id)
            except MissingRun as error:
                raise DashboardBindingError(f"Run '{run_id}' is not linked to this project.") from error
        return runs

    async def create_dashboard(
        self,
        project_id: str,
        user_id: str,
        *,
        run_id: str | None = None,
        title: str | None = None,
    ) -> DashboardDetail:
        await self.workspace_service.get_project(project_id, user_id)
        async with self._lock:
            if await self.repository.get(project_id, user_id) is not None:
                raise DashboardAlreadyExists(project_id)
            run = None
            if run_id is not None:
                try:
                    run = await self.run_service.get_run(run_id, user_id, project_id)
                except MissingRun as error:
                    raise DashboardNotFound(run_id) from error
                if run.status not in TERMINAL_DASHBOARD_STATUSES:
                    raise DashboardNoEvidenceRun("Select a completed or partial research run.")
            else:
                for summary in await self.run_service.list_runs(user_id, project_id):
                    if summary.status in TERMINAL_DASHBOARD_STATUSES:
                        run = await self.run_service.get_run(summary.id, user_id, project_id)
                        break
            if run is None:
                raise DashboardNoEvidenceRun(
                    "No completed or partial research run is linked to this project. "
                    "Run research first, then create the dashboard."
                )
            document = default_dashboard_document(run, title=title)
            view = resolve_dashboard(document, {run.id: run}, project_id=project_id)
            timestamp = _now()
            version = DashboardVersion(
                version_number=1,
                summary=f"Created from research run {run.id}.",
                created_at=timestamp,
                created_by=user_id,
                document=document,
                view=view,
            )
            state = DashboardState(
                id=f"dash-{uuid.uuid4().hex[:12]}",
                project_id=project_id,
                owner_id=user_id,
                created_at=timestamp,
                updated_at=timestamp,
                versions=[version],
            )
            await self.repository.create(state)
            await self._audit(
                "dashboard.created", actor_user_id=user_id, target_type="dashboard",
                target_id=state.id, project_id=project_id, details={"source_run_id": run.id},
            )
            return self.detail(state)

    async def apply_edits(
        self,
        project_id: str,
        user_id: str,
        request: DashboardEditRequest,
        *,
        actor: str = "user",
    ) -> DashboardDetail:
        await self.workspace_service.get_project(project_id, user_id)
        async with self._lock:
            state = await self.repository.get(project_id, user_id)
            if state is None:
                raise DashboardNotFound(project_id)
            current = state.current
            if request.base_version_number is not None and request.base_version_number != current.version_number:
                raise DashboardVersionConflict(
                    f"Dashboard changed since version {request.base_version_number}; current version is {current.version_number}."
                )
            try:
                document = _apply_edit(current.document, request.ops)
            except (DashboardEditError, ValueError) as error:
                raise DashboardEditError(str(error)) from error
            force_version = any(isinstance(op, RefreshWidgetOp) for op in request.ops)
            if document == current.document and not force_version:
                return self.detail(state)
            runs = await self._runs_for_document(document, project_id, user_id)
            try:
                view = resolve_dashboard(document, runs, project_id=project_id)
            except DashboardValidationError as error:
                raise DashboardBindingError(str(error)) from error
            timestamp = _now()
            version = DashboardVersion(
                version_number=current.version_number + 1,
                summary=request.summary.strip() or "Dashboard edited.",
                created_at=timestamp,
                created_by=actor,
                document=document,
                view=view,
            )
            state.versions.append(version)
            state.updated_at = timestamp
            await self.repository.save(state)
            await self._audit(
                "dashboard.edited", actor_user_id=actor, actor_role=actor,
                target_type="dashboard", target_id=state.id, project_id=project_id,
                details={"version_number": version.version_number, "summary": version.summary},
            )
            return self.detail(state)

    async def rollback(
        self,
        project_id: str,
        user_id: str,
        version_number: int,
        *,
        actor: str = "user",
    ) -> DashboardDetail:
        await self.workspace_service.get_project(project_id, user_id)
        async with self._lock:
            state = await self.repository.get(project_id, user_id)
            if state is None:
                raise DashboardNotFound(project_id)
            current = state.current
            target = next((item for item in state.versions if item.version_number == version_number), None)
            if target is None:
                raise DashboardNotFound(f"version {version_number}")
            if target.version_number == current.version_number:
                return self.detail(state)
            timestamp = _now()
            version = DashboardVersion(
                version_number=current.version_number + 1,
                summary=f"Restored version {version_number}.",
                created_at=timestamp,
                created_by=actor,
                restored_from_version_number=version_number,
                document=target.document.model_copy(deep=True),
                view=target.view.model_copy(deep=True),
            )
            state.versions.append(version)
            state.updated_at = timestamp
            await self.repository.save(state)
            await self._audit(
                "dashboard.rolled_back", actor_user_id=actor, actor_role=actor,
                target_type="dashboard", target_id=state.id, project_id=project_id,
                details={"version_number": version.version_number, "restored_from": version_number},
            )
            return self.detail(state)


__all__ = [
    "DashboardAlreadyExists",
    "DashboardEditError",
    "DashboardNoEvidenceRun",
    "DashboardNotFound",
    "DashboardService",
    "DashboardVersionConflict",
]
