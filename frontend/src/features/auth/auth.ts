const TOKEN_KEY = "tracer.auth.token";
const EMAIL_KEY = "tracer.auth.email";

export type AuthApi = {
  register(email: string, password: string): Promise<void>;
  login(email: string, password: string): Promise<void>;
};

export function getToken(): string | undefined {
  return window.localStorage.getItem(TOKEN_KEY) || undefined;
}

export function getUserEmail(): string | undefined {
  return window.localStorage.getItem(EMAIL_KEY) || undefined;
}

export function getUserInitials(email?: string): string {
  return (email || "Demo user")
    .split("@")[0]
    .split(/[.\-_]/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("") || "DU";
}

export function storeSession(token: string, email: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
  window.localStorage.setItem(EMAIL_KEY, email);
}

export function clearSession(): void {
  window.localStorage.removeItem(TOKEN_KEY);
  window.localStorage.removeItem(EMAIL_KEY);
}

export function httpAuthApi(baseUrl: string): AuthApi {
  const request = async (path: string, email: string, password: string) => {
    const response = await fetch(`${baseUrl}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const body = await response.json().catch(() => undefined);
    if (!response.ok) {
      throw new Error(body?.error?.message || `Authentication failed (${response.status})`);
    }
    storeSession(body.token, body.email);
  };
  return {
    register: (email, password) => request("/auth/register", email, password),
    login: (email, password) => request("/auth/login", email, password),
  };
}

/** Login/register only work against the real API; fixtures never authenticate. */
export const authApi = import.meta.env.VITE_API_BASE_URL
  ? httpAuthApi(import.meta.env.VITE_API_BASE_URL.replace(/\/$/, ""))
  : undefined;

/** True when the workspace should require a signed-in session. */
export const authEnabled = authApi !== undefined;
