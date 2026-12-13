import { useState } from "react";
import type { FormEvent } from "react";
import { authApi } from "./auth";

type AuthPageProps = {
  api?: typeof authApi;
  onAuthenticated: (email: string) => void;
  onBack: () => void;
};

export function AuthPage({ api, onAuthenticated, onBack }: AuthPageProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string>();
  const [submitting, setSubmitting] = useState(false);

  if (!api) {
    return (
      <main className="auth-page">
        <section className="intake-surface" aria-labelledby="auth-title">
          <div className="section-marker section-marker-dark">ACCOUNT</div>
          <h1 id="auth-title">Sign in to Tracer</h1>
          <div className="detail-empty detail-provider-warning"><span aria-hidden="true">!</span><p>Authentication needs the API base URL. Set <code>VITE_API_BASE_URL</code> in <code>frontend/.env</code> to enable accounts; fixture mode stays open for offline UI development.</p></div>
          <button className="button button-dark" type="button" onClick={onBack}>Back to landing</button>
        </section>
      </main>
    );
  }

  const submit = async (event: FormEvent) => {
      event.preventDefault();
      setError(undefined);
      setSubmitting(true);
      try {
        await api[mode](email, password);
        onAuthenticated(email);
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Authentication failed.");
      } finally {
        setSubmitting(false);
      }
    };

  return (
    <main className="auth-page">
      <section className="intake-surface" aria-labelledby="auth-title">
        <div className="intake-heading">
          <div>
            <div className="section-marker section-marker-dark">ACCOUNT</div>
            <h1 id="auth-title">{mode === "login" ? "Welcome back" : "Create your account"}</h1>
            <p>{mode === "login" ? "Sign in to open your research workspace." : "One account keeps every run and report owned by you."}</p>
          </div>
        </div>
        <form onSubmit={submit} aria-label="Authentication form">
          <label className="form-field">
            <span>Email</span>
            <input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required autoComplete="email" />
          </label>
          <label className="form-field">
            <span>Password{mode === "register" ? " (at least 8 characters)" : ""}</span>
            <input type="password" value={password} onChange={(event) => setPassword(event.target.value)} required minLength={mode === "register" ? 8 : undefined} autoComplete={mode === "login" ? "current-password" : "new-password"} />
          </label>
          {error ? <div className="detail-empty detail-provider-warning" role="alert"><span aria-hidden="true">!</span><p>{error}</p></div> : null}
          <div className="auth-actions">
            <button className="button button-dark" type="submit" disabled={submitting}>{submitting ? "Working…" : mode === "login" ? "Sign in" : "Create account"}</button>
            <button className="auth-switch" type="button" onClick={() => { setMode(mode === "login" ? "register" : "login"); setError(undefined); }}>
              {mode === "login" ? "Need an account? Register" : "Already registered? Sign in"}
            </button>
          </div>
        </form>
        <button className="auth-back" type="button" onClick={onBack}>← Back to landing</button>
      </section>
    </main>
  );
}
