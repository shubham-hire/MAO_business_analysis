import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { createFixtureWorkspaceApi, type WorkspaceApi } from "./api";
import { WorkspacePage } from "./WorkspacePage";

function IntegrationHarness({ api }: { api: WorkspaceApi }) {
  const [projectId, setProjectId] = useState<string | undefined>();
  return (
    <WorkspacePage
      projectId={projectId}
      userEmail="founder@example.com"
      onNavigateProject={(nextProjectId) => setProjectId(nextProjectId)}
      onOpenBriefs={() => {}}
      apiProp={api}
    />
  );
}

describe("Workspace fixture integration", () => {
  it(
    "completes a project setup, profile edit and multi-conversation chat journey",
    async () => {
      const user = userEvent.setup();
      const api = createFixtureWorkspaceApi();
      render(<IntegrationHarness api={api} />);

      expect(
        await screen.findByRole("heading", { name: "Create your first project" }),
      ).toBeInTheDocument();

      await user.click(screen.getByRole("button", { name: "New project" }));
      await user.type(screen.getByLabelText("Project name"), "TrailMate");
      await user.click(screen.getByRole("button", { name: "Create project" }));

      expect(
        await screen.findByRole("heading", { level: 1, name: "TrailMate" }),
      ).toBeInTheDocument();
      expect(
        screen.getByText(
          "No product description captured yet. Use Edit profile to describe what you are building.",
        ),
      ).toBeInTheDocument();
      expect(screen.getAllByText("Not captured yet")).toHaveLength(3);

      await user.click(screen.getByRole("button", { name: "Edit profile" }));
      await user.type(screen.getByLabelText("Product name"), "TrailMate Go");
      await user.type(
        screen.getByLabelText("Product description"),
        "Offline trail maps for weekend hikers.",
      );
      await user.type(screen.getByLabelText("Target customer"), "Weekend hikers");
      await user.type(screen.getByLabelText("Region"), "India");
      await user.type(screen.getByLabelText("Price minimum"), "1000");
      await user.type(screen.getByLabelText("Price maximum"), "5000");
      await user.type(screen.getByLabelText("Competitors"), "AllTrails, Komoot, alltrails");
      await user.click(screen.getByRole("button", { name: "Save changes" }));

      expect(await screen.findByText("Weekend hikers")).toBeInTheDocument();
      expect(screen.getByText("Offline trail maps for weekend hikers.")).toBeInTheDocument();
      expect(screen.getByText("INR 1000 – 5000")).toBeInTheDocument();
      expect(screen.getByText("AllTrails")).toBeInTheDocument();
      expect(screen.getByText("Komoot")).toBeInTheDocument();
      expect(screen.getByText("TrailMate Go", { selector: "p.ws-product-name" })).toBeInTheDocument();

      expect(
        await screen.findByText("Start a conversation about this project"),
      ).toBeInTheDocument();
      const composer = screen.getByLabelText("Message");
      await user.type(composer, "What do you know about my product?");
      await user.click(screen.getByRole("button", { name: "Send" }));

      expect(
        await screen.findByText("What do you know about my product?", {
          selector: "p.ws-message-content",
        }),
      ).toBeInTheDocument();
      expect(
        await screen.findByText(/Preview mode \(no API server configured\)/),
      ).toBeInTheDocument();
      expect(screen.getByText("Preview")).toBeInTheDocument();
      expect(composer).toHaveValue("");

      const select = screen.getByRole("combobox", { name: "Conversation" });
      await waitFor(() => expect(select).not.toHaveValue(""));
      const firstConversationId = (select as HTMLSelectElement).value;

      await user.click(screen.getByRole("button", { name: "New conversation" }));
      expect(
        await screen.findByText("Start a conversation about this project"),
      ).toBeInTheDocument();
      expect(screen.queryByText("What do you know about my product?", {
        selector: "p.ws-message-content",
      })).not.toBeInTheDocument();

      await user.type(composer, "Pricing question");
      await user.click(screen.getByRole("button", { name: "Send" }));
      expect(
        await screen.findByText("Pricing question", { selector: "p.ws-message-content" }),
      ).toBeInTheDocument();
      expect(screen.getAllByText(/Preview mode \(no API server configured\)/)).toHaveLength(1);
      await waitFor(() => expect(select).not.toHaveValue(firstConversationId));
      const secondConversationId = (select as HTMLSelectElement).value;
      expect(secondConversationId).not.toBe(firstConversationId);
      expect(
        screen.getByRole("option", { name: "What do you know about my product?" }),
      ).toBeInTheDocument();

      await user.selectOptions(
        select,
        screen.getByRole("option", { name: "What do you know about my product?" }),
      );

      expect(
        await screen.findByText("What do you know about my product?", {
          selector: "p.ws-message-content",
        }),
      ).toBeInTheDocument();
      expect(
        screen.queryByText("Pricing question", { selector: "p.ws-message-content" }),
      ).not.toBeInTheDocument();
      expect(screen.getAllByText(/Preview mode \(no API server configured\)/)).toHaveLength(1);
      expect(select).toHaveValue(firstConversationId);
    },
    15000,
  );
});
