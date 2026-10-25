import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AuthPage } from "./AuthPage";

const api = {
  register: vi.fn().mockResolvedValue(undefined),
  login: vi.fn().mockResolvedValue(undefined),
};

describe("AuthPage", () => {
  it("signs in and reports the authenticated email", async () => {
    const onAuthenticated = vi.fn();
    render(<AuthPage api={api} onAuthenticated={onAuthenticated} onBack={vi.fn()} />);

    await userEvent.type(screen.getByLabelText(/email/i), "demo@example.com");
    await userEvent.type(screen.getByLabelText(/password/i), "password123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(api.login).toHaveBeenCalledWith("demo@example.com", "password123");
    expect(onAuthenticated).toHaveBeenCalledWith("demo@example.com");
  });

  it("switches to registration and validates the input server-side", async () => {
    const failing = {
      register: vi.fn().mockRejectedValue(new Error("Password must be at least 8 characters.")),
      login: vi.fn(),
    };
    render(<AuthPage api={failing} onAuthenticated={vi.fn()} onBack={vi.fn()} />);

    await userEvent.click(screen.getByRole("button", { name: /need an account/i }));
    expect(screen.getByRole("heading", { name: /create your account/i })).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText(/email/i), "demo@example.com");
    await userEvent.type(screen.getByLabelText(/password/i), "short");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/at least 8 characters/i);
    expect(failing.register).toHaveBeenCalled();
  });

  it("explains that authentication needs the API base URL", () => {
    render(<AuthPage api={undefined} onAuthenticated={vi.fn()} onBack={vi.fn()} />);
    expect(screen.getByText(/VITE_API_BASE_URL/)).toBeInTheDocument();
  });
});
