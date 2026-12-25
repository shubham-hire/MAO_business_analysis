import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AdminPage } from "./AdminPage";
import type { AdminApi } from "./api";

function makeApi(overrides?: Partial<AdminApi>): AdminApi {
  return {
    listUsers: vi.fn().mockResolvedValue([
      {
        id: "user-1",
        email: "pending@example.com",
        role: "user",
        approvalStatus: "pending",
        createdAt: "2026-12-25T10:00:00Z",
      },
      {
        id: "user-admin",
        email: "admin@example.com",
        role: "admin",
        approvalStatus: "approved",
        createdAt: "2026-12-24T10:00:00Z",
      },
    ]),
    setUserApproval: vi.fn().mockResolvedValue({
      id: "user-1",
      email: "pending@example.com",
      role: "user",
      approvalStatus: "approved",
      createdAt: "2026-12-25T10:00:00Z",
    }),
    listAuditLogs: vi.fn().mockResolvedValue([
      {
        id: "audit-1",
        timestamp: "2026-12-25T10:05:00Z",
        actorUserId: "user-1",
        actorRole: "user",
        action: "run.created",
        targetType: "run",
        targetId: "run-123",
        projectId: "proj-1",
        outcome: "success",
        ipHash: null,
        details: {},
      },
    ]),
    getUsage: vi.fn().mockResolvedValue({
      registeredUsers: 2,
      pendingUsers: 1,
      runsCreated: 5,
      auditEvents: 12,
    }),
    getHealth: vi.fn().mockResolvedValue({
      status: "ok",
      database: "ok",
      auditStore: "ok",
      workerMode: "redis",
    }),
    getReadyz: vi.fn().mockResolvedValue({
      status: "ok",
      checks: { database: "ok", redis: "ok", queue_depth: "0" },
    }),
    listProjectAuditLogs: vi.fn().mockResolvedValue([]),
    ...overrides,
  };
}

describe("AdminPage", () => {
  it("blocks non-admin users from admin views", () => {
    const api = makeApi();
    render(
      <AdminPage
        userEmail="founder@example.com"
        userRole="user"
        onOpenWorkspace={vi.fn()}
        onLogout={vi.fn()}
        apiProp={api}
      />,
    );
    expect(screen.getByRole("heading", { name: /administrator access required/i })).toBeInTheDocument();
    expect(api.listUsers).not.toHaveBeenCalled();
  });

  it("approves pending users, filters audit logs, and shows usage and health", async () => {
    const user = userEvent.setup();
    const api = makeApi();
    render(
      <AdminPage
        userEmail="admin@example.com"
        userRole="admin"
        onOpenWorkspace={vi.fn()}
        onLogout={vi.fn()}
        apiProp={api}
      />,
    );

    expect(await screen.findByText("pending@example.com")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Approve" }));
    expect(api.setUserApproval).toHaveBeenCalledWith("user-1", "approved");

    await user.click(screen.getByRole("button", { name: "Audit logs" }));
    expect(await screen.findByText("run.created")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Filter by action"), "run.created");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(api.listAuditLogs).toHaveBeenLastCalledWith({
      action: "run.created",
      outcome: undefined,
      projectId: undefined,
      limit: 100,
    });

    await user.click(screen.getByRole("button", { name: /usage & health/i }));
    expect(await screen.findByText("12")).toBeInTheDocument();
    expect(screen.getByText(/queue_depth/i)).toBeInTheDocument();
  });
});
