import type { ReactNode } from "react";

export function SectionLoading({ label = "Loading" }: { label?: string }) {
  return (
    <div className="run-section-loading" role="status" aria-live="polite">
      <span className="run-section-loading-label">{label}</span>
      <span className="run-section-loading-track" aria-hidden="true"><span /></span>
    </div>
  );
}

export function SectionError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="feedback-panel feedback-error run-section-error" role="alert">
      <span className="feedback-icon" aria-hidden="true">!</span>
      <div>
        <h3>Could not load this section</h3>
        <p>{message}</p>
        <button className="button button-dark" type="button" onClick={onRetry}>Try again</button>
      </div>
    </div>
  );
}

export function SectionEmpty({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="run-section-empty">
      <div className="section-marker section-marker-dark">No data</div>
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  );
}