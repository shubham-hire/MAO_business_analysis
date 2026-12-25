import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ProjectAuditPanel } from "./ProjectAuditPanel";

describe("ProjectAuditPanel", () => {
  it("renders project audit events and refreshes", async () => {
    const user = userEvent.setup();
    const onRefresh = vi.fn();
    render(
      <ProjectAuditPanel
        records={[
          {
            id: "audit-1",
            timestamp: "2026-12-25T10:00:00Z",
            actorUserId: "user-1",
            actorRole: "user",
            action: "dashboard.edited",
            targetType: "dashboard",
            targetId: "dash-1",
            projectId: "proj-1",
            outcome: "success",
            ipHash: null,
            details: {},
          },
        ]}
        loading={false}
        error=""
        onRefresh={onRefresh}
      />,
    );
    expect(screen.getByText("dashboard.edited")).toBeInTheDocument();
    expect(screen.getByText("dashboard:dash-1")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Refresh" }));
    expect(onRefresh).toHaveBeenCalledOnce();
  });
});
