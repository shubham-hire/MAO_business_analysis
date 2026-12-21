import { useState, type FormEvent } from "react";
import { parseProfileForm, type ProfileFormSubmission, type ProfileFormValues } from "./profileForm";

type ProductProfileFormProps = {
  initialValues: ProfileFormValues;
  submitLabel: string;
  busy?: boolean;
  submitError?: string;
  onSubmit: (submission: ProfileFormSubmission) => void;
  onCancel?: () => void;
};

export function ProductProfileForm({
  initialValues,
  submitLabel,
  busy = false,
  submitError = "",
  onSubmit,
  onCancel,
}: ProductProfileFormProps) {
  const [values, setValues] = useState<ProfileFormValues>(initialValues);
  const [localError, setLocalError] = useState("");

  function update<K extends keyof ProfileFormValues>(field: K, value: ProfileFormValues[K]) {
    setValues((current) => ({ ...current, [field]: value }));
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const parsed = parseProfileForm(values);
    if (!parsed.ok) {
      setLocalError(parsed.error);
      return;
    }
    setLocalError("");
    onSubmit(parsed.value);
  }

  const error = localError || submitError;

  return (
    <form className="ws-profile-form" onSubmit={handleSubmit} noValidate>
      {error ? <div className="ws-form-error" role="alert">{error}</div> : null}
      <div className="ws-field">
        <label htmlFor="ws-project-name">Project name</label>
        <input
          id="ws-project-name"
          className="ws-input"
          value={values.projectName}
          maxLength={160}
          onChange={(event) => update("projectName", event.target.value)}
          required
        />
      </div>
      <div className="ws-field-row">
        <div className="ws-field">
          <label htmlFor="ws-product-name">Product name</label>
          <input
            id="ws-product-name"
            className="ws-input"
            value={values.productName}
            maxLength={160}
            onChange={(event) => update("productName", event.target.value)}
          />
        </div>
        <div className="ws-field">
          <label htmlFor="ws-target-customer">Target customer</label>
          <input
            id="ws-target-customer"
            className="ws-input"
            value={values.targetCustomer}
            maxLength={500}
            onChange={(event) => update("targetCustomer", event.target.value)}
          />
        </div>
      </div>
      <div className="ws-field">
        <label htmlFor="ws-product-description">Product description</label>
        <textarea
          id="ws-product-description"
          className="ws-input ws-textarea"
          value={values.productDescription}
          maxLength={5000}
          rows={3}
          onChange={(event) => update("productDescription", event.target.value)}
        />
      </div>
      <div className="ws-field-row ws-field-row-4">
        <div className="ws-field">
          <label htmlFor="ws-region">Region</label>
          <input
            id="ws-region"
            className="ws-input"
            value={values.region}
            maxLength={160}
            onChange={(event) => update("region", event.target.value)}
          />
        </div>
        <div className="ws-field">
          <label htmlFor="ws-price-minimum">Price minimum</label>
          <input
            id="ws-price-minimum"
            className="ws-input"
            type="number"
            min="0"
            step="any"
            value={values.priceMinimum}
            onChange={(event) => update("priceMinimum", event.target.value)}
          />
        </div>
        <div className="ws-field">
          <label htmlFor="ws-price-maximum">Price maximum</label>
          <input
            id="ws-price-maximum"
            className="ws-input"
            type="number"
            min="0"
            step="any"
            value={values.priceMaximum}
            onChange={(event) => update("priceMaximum", event.target.value)}
          />
        </div>
        <div className="ws-field">
          <label htmlFor="ws-price-currency">Currency</label>
          <input
            id="ws-price-currency"
            className="ws-input"
            value={values.priceCurrency}
            maxLength={3}
            onChange={(event) => update("priceCurrency", event.target.value)}
          />
        </div>
      </div>
      <div className="ws-field">
        <label htmlFor="ws-competitors">Competitors</label>
        <input
          id="ws-competitors"
          className="ws-input"
          value={values.competitors}
          placeholder="Comma-separated names"
          onChange={(event) => update("competitors", event.target.value)}
        />
      </div>
      <div className="ws-field">
        <label htmlFor="ws-additional-context">Additional context</label>
        <textarea
          id="ws-additional-context"
          className="ws-input ws-textarea"
          value={values.additionalContext}
          maxLength={3000}
          rows={2}
          onChange={(event) => update("additionalContext", event.target.value)}
        />
      </div>
      <div className="ws-form-actions">
        <button className="ws-button ws-button-primary" type="submit" disabled={busy}>
          {busy ? "Saving…" : submitLabel}
        </button>
        {onCancel ? (
          <button className="ws-button" type="button" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
        ) : null}
      </div>
    </form>
  );
}
