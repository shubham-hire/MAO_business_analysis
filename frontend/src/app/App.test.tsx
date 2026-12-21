import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const authMock = vi.hoisted(() => ({
  authEnabled: false,
  token: undefined as string | undefined,
  email: undefined as string | undefined,
  login: vi.fn(),
  register: vi.fn(),
}));

vi.mock("../features/auth/auth", async () => {
  const actual = await vi.importActual<typeof import("../features/auth/auth")>("../features/auth/auth");
  return {
    ...actual,
    get authEnabled() {
      return authMock.authEnabled;
    },
    get authApi() {
      return authMock.authEnabled ? { login: authMock.login, register: authMock.register } : undefined;
    },
    getToken: () => authMock.token,
    getUserEmail: () => authMock.email,
    clearSession: () => {
      authMock.token = undefined;
      authMock.email = undefined;
    },
  };
});

import { App } from "./App";

describe("App routing and auth guard", () => {
  beforeEach(() => {
    authMock.authEnabled = false;
    authMock.token = undefined;
    authMock.email = undefined;
    authMock.login.mockReset();
    authMock.register.mockReset();
    window.history.pushState({}, "", "/");
  });

  it("opens the product workspace from the landing page in fixture mode", async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole("button", { name: /start a research run/i }));

    expect(await screen.findByRole("heading", { name: "Create your first project" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/workspace");
  });

  it("returns to the workspace from the briefs top navigation", async () => {
    const user = userEvent.setup();
    window.history.pushState({}, "", "/briefs");
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Welcome to Tracer" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Product workspace" }));

    expect(await screen.findByRole("heading", { name: "Create your first project" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/workspace");
  });

  it("opens the workspace after signing in from a workspace deep link", async () => {
    const user = userEvent.setup();
    authMock.authEnabled = true;
    authMock.login.mockImplementation(async (email: string) => {
      authMock.token = "jwt-token";
      authMock.email = email;
    });
    window.history.pushState({}, "", "/workspace");

    render(<App />);
    expect(screen.getByRole("heading", { name: /welcome back/i })).toBeInTheDocument();

    await user.type(screen.getByLabelText(/email/i), "founder@example.com");
    await user.type(screen.getByLabelText(/password/i), "password123");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Create your first project" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/workspace");
  });

  it("redirects legacy /runs and /runs/new paths to the briefs workspace", async () => {
    window.history.pushState({}, "", "/runs/new");
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Welcome to Tracer" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/briefs");
  });

  it("opens a legacy /runs/:id link in the brief workspace and canonicalizes the URL", async () => {
    window.history.pushState({}, "", "/runs/run-001");
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Sustainable packaging subscription" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/briefs/run-001");
  });

  it("requires authentication before rendering briefs when auth is enabled", async () => {
    const user = userEvent.setup();
    authMock.authEnabled = true;
    authMock.login.mockImplementation(async (email: string) => {
      authMock.token = "jwt-token";
      authMock.email = email;
    });
    window.history.pushState({}, "", "/briefs");

    render(<App />);

    expect(screen.getByRole("heading", { name: /welcome back/i })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Welcome to Tracer" })).not.toBeInTheDocument();

    await user.type(screen.getByLabelText(/email/i), "founder@example.com");
    await user.type(screen.getByLabelText(/password/i), "password123");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Welcome to Tracer" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(screen.getByRole("heading", { name: /find out if your product idea has a market/i })).toBeInTheDocument();
  });

  it("signs out of the workspace to the landing page when auth is enabled", async () => {
    const user = userEvent.setup();
    authMock.authEnabled = true;
    authMock.token = "jwt-token";
    authMock.email = "founder@example.com";
    window.history.pushState({}, "", "/workspace");

    render(<App />);

    expect(await screen.findByRole("heading", { name: "Create your first project" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sign out" }));

    expect(screen.getByRole("heading", { name: /find out if your product idea has a market/i })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/");
    expect(authMock.token).toBeUndefined();
  });
});
