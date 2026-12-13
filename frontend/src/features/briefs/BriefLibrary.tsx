import type { FormEvent } from "react";
import { Icon } from "../../components/Icon";
import { briefExamples, type BriefExample, type BriefMode, type BriefValues } from "./briefsTypes";

type BriefLibraryProps = {
  prompt: string;
  onPromptChange: (value: string) => void;
  showDetails: boolean;
  onToggleDetails: () => void;
  values: BriefValues;
  onFieldChange: <K extends keyof BriefValues>(field: K, value: BriefValues[K]) => void;
  mode: BriefMode;
  onModeChange: (mode: BriefMode) => void;
  submitting: boolean;
  submitError: string;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onStartExample: (example: BriefExample) => void;
  onBlank: () => void;
};

export function BriefLibrary({
  prompt,
  onPromptChange,
  showDetails,
  onToggleDetails,
  values,
  onFieldChange,
  mode,
  onModeChange,
  submitting,
  submitError,
  onSubmit,
  onStartExample,
  onBlank,
}: BriefLibraryProps) {
  const canSubmit = prompt.trim().length > 0 || values.description.trim().length > 0;

  return (
    <main className="brief-library">
      <div className="brief-library-inner">
        <header className="brief-welcome">
          <div className="brief-welcome-head">
            <div>
              <div className="brief-eyebrow">001 / Research brief</div>
              <h1>Welcome to Tracer</h1>
            </div>
            <div className="brief-entry-actions">
              <button className="brief-outline" type="button" onClick={() => onStartExample(briefExamples.find((example) => example.kind === "fill") ?? briefExamples[0])}><Icon name="plus" /> Start with your product idea</button>
              <button className="brief-outline" type="button" onClick={onBlank}><Icon name="plus" /> Blank brief</button>
            </div>
          </div>
          <p className="brief-lede">Describe the market you are testing. Tracer will turn it into a brief, a research plan, and an evidence trail.</p>
        </header>

        <form className="brief-composer" onSubmit={onSubmit}>
          <textarea
            value={prompt}
            onChange={(event) => onPromptChange(event.target.value)}
            placeholder="Describe the product, customer, region and the question you are trying to answer."
            rows={5}
            aria-label="Describe the market you are testing"
          />
          <div className="brief-composer-foot">
            <button className="brief-icon-button" type="button" aria-label="Attach a file" title="Attach a file">
              <svg viewBox="0 0 20 20" fill="none"><path d="M10 14V5m0 0L7 8m3-3 3 3M5 13v4a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1v-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
            </button>
            <div className="brief-modes" role="group" aria-label="Research mode">
              <button type="button" className={mode === "quick" ? "is-active" : ""} onClick={() => onModeChange("quick")}>Quick pass</button>
              <button type="button" className="is-disabled" disabled title="Live research providers are not configured in this offline slice.">Deep pass</button>
            </div>
            <span className="brief-agent-pill">Tracer Agent</span>
            <button className="brief-icon-button" type="button" aria-label="Voice input" title="Voice input is not available in this prototype">
              <svg viewBox="0 0 20 20" fill="none"><rect x="8" y="3" width="4" height="9" rx="2" stroke="currentColor" strokeWidth="1.5" /><path d="M5 10a5 5 0 0 0 10 0M10 15v3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg>
            </button>
            <button className="brief-send" type="submit" disabled={submitting || !canSubmit} aria-label="Create brief">
              <svg viewBox="0 0 20 20" fill="none"><path d="M4 16 16 4M6 16 16 4M16 4H8m8 0-8 8" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
            </button>
          </div>
        </form>

        <div className="brief-context-row">
          <button className="brief-text-button" type="button" onClick={onToggleDetails}>
            {showDetails ? "Hide brief details" : "Add brief details"}
          </button>
          <span>or keep it open — Tracer will ask for what it needs</span>
        </div>

        {showDetails ? <BriefDetails values={values} onChange={onFieldChange} /> : null}

        {submitError ? <div className="brief-error" role="alert">{submitError}</div> : null}

        <div className="brief-feature-pill">
          <span className="brief-feature-tag">Quick pass</span>
          <span>Explore the market in seconds.</span>
          <button type="button" onClick={() => onModeChange("quick")}>Try it <Icon name="arrowUpRight" /></button>
        </div>

        <section className="brief-inspiration" aria-labelledby="inspiration-title">
          <div className="brief-section-head">
            <h2 id="inspiration-title">Need inspiration?</h2>
            <span>Illustrative examples</span>
          </div>
          <div className="brief-example-grid">
            {briefExamples.map((example) => (
              <button key={example.id} className="brief-example-card" type="button" onClick={() => onStartExample(example)}>
                <span className={`brief-example-thumb tone-${example.tone}`} aria-hidden="true" />
                <span className="brief-example-body">
                  <span className="brief-example-kicker">{example.category}</span>
                  <strong>{example.title}</strong>
                  <span className="brief-example-meta">{example.meta}</span>
                </span>
                <span className="brief-example-action">{example.kind === "sample" ? "Open" : "Use"} <Icon name="arrowUpRight" /></span>
              </button>
            ))}
          </div>
        </section>

        <footer className="brief-footnote">
          Offline slice · No research providers configured · Missing data stays visible
        </footer>
      </div>
    </main>
  );
}

function BriefDetails({ values, onChange }: { values: BriefValues; onChange: <K extends keyof BriefValues>(field: K, value: BriefValues[K]) => void }) {
  return (
    <div className="brief-details" aria-label="Brief details">
      <div className="brief-details-head">
        <span>Brief details</span>
        <small>Optional — the prompt is still the main input</small>
      </div>
      <div className="brief-details-grid">
        <label>
          <span>Product name</span>
          <input value={values.productName} onChange={(event) => onChange("productName", event.target.value)} placeholder="TrailMate Go" />
        </label>
        <label className="brief-field-wide">
          <span>What are you researching?</span>
          <textarea rows={3} value={values.description} onChange={(event) => onChange("description", event.target.value)} placeholder="Describe the product or idea in plain language." />
        </label>
        <label>
          <span>Target customer</span>
          <input value={values.targetCustomer} onChange={(event) => onChange("targetCustomer", event.target.value)} placeholder="Weekend hikers" />
        </label>
        <label>
          <span>Region</span>
          <input value={values.region} onChange={(event) => onChange("region", event.target.value)} placeholder="India" />
        </label>
        <label>
          <span>Minimum price</span>
          <input inputMode="decimal" value={values.minimumPrice} onChange={(event) => onChange("minimumPrice", event.target.value)} placeholder="49" />
        </label>
        <label>
          <span>Maximum price</span>
          <input inputMode="decimal" value={values.maximumPrice} onChange={(event) => onChange("maximumPrice", event.target.value)} placeholder="149" />
        </label>
        <label>
          <span>Currency</span>
          <select value={values.currency} onChange={(event) => onChange("currency", event.target.value)}>
            <option value="INR">INR · ₹</option>
            <option value="USD">USD · $</option>
            <option value="GBP">GBP · £</option>
            <option value="EUR">EUR · €</option>
          </select>
        </label>
        <label className="brief-field-wide">
          <span>Known competitors</span>
          <input value={values.competitors} onChange={(event) => onChange("competitors", event.target.value)} placeholder="Comma separated" />
        </label>
      </div>
      <div className="brief-details-foot">
        <span>Prices are used only to shape the market boundary.</span>
      </div>
    </div>
  );
}