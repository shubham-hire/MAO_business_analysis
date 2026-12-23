import { useState } from "react";
import { Icon } from "../../components/Icon";
import type { Project, ProjectUpdate } from "./api";
import { ProductProfileForm } from "./ProductProfileForm";
import { profileFormValues, type ProfileFormSubmission } from "./profileForm";

type ProjectOverviewProps = {
  project: Project;
  onSaveProject: (update: ProjectUpdate) => Promise<void>;
  onOpenBriefs: () => void;
};

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(date);
}

export function ProjectOverview({ project, onSaveProject, onOpenBriefs }: ProjectOverviewProps) {
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const profile = project.productProfile;

  function handleEditToggle() {
    setSaveError("");
    setEditing((current) => !current);
  }

  async function handleSubmit(submission: ProfileFormSubmission) {
    setSaving(true);
    setSaveError("");
    try {
      await onSaveProject({ name: submission.name, productProfile: submission.productProfile });
      setEditing(false);
    } catch (caught) {
      setSaveError(caught instanceof Error ? caught.message : "We could not save this project.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="ws-overview">
      <header className="ws-overview-header">
        <div>
          <span className="ws-eyebrow">Project workspace · Updated {formatDate(project.updatedAt)}</span>
          <h1 className="ws-overview-title">{project.name}</h1>
        </div>
        {!editing ? (
          <button type="button" className="ws-button" onClick={handleEditToggle}>
            <Icon name="pencil" size={14} />
            <span>Edit profile</span>
          </button>
        ) : null}
      </header>

      {editing ? (
        <section className="ws-card" aria-labelledby="ws-edit-profile-heading">
          <div className="ws-card-head">
            <div>
              <h2 id="ws-edit-profile-heading" className="ws-card-title">Edit project profile</h2>
              <p className="ws-card-subtitle">These saved details are available to every conversation in this project.</p>
            </div>
          </div>
          <ProductProfileForm
            key={project.updatedAt}
            initialValues={profileFormValues(project.name, profile)}
            submitLabel="Save changes"
            busy={saving}
            submitError={saveError}
            onSubmit={(submission) => { void handleSubmit(submission); }}
            onCancel={handleEditToggle}
          />
        </section>
      ) : (
        <section className="ws-card" aria-labelledby="ws-profile-heading">
          <div className="ws-card-head">
            <div>
              <h2 id="ws-profile-heading" className="ws-card-title">Product profile</h2>
              <p className="ws-card-subtitle">Saved project memory · available to the assistant on the right</p>
            </div>
          </div>
          {profile.productName ? <p className="ws-product-name">{profile.productName}</p> : null}
          <p className={profile.productDescription ? "ws-description" : "ws-description is-empty"}>
            {profile.productDescription || "No product description captured yet. Use Edit profile to describe what you are building."}
          </p>
          <dl className="ws-facts">
            <div>
              <dt>Target customer</dt>
              <dd>{profile.targetCustomer || "Not captured yet"}</dd>
            </div>
            <div>
              <dt>Region</dt>
              <dd>{profile.region || "Not captured yet"}</dd>
            </div>
            <div>
              <dt>Price range</dt>
              <dd>
                {profile.priceRange
                  ? `${profile.priceRange.currency} ${profile.priceRange.minimum} – ${profile.priceRange.maximum}`
                  : "Not captured yet"}
              </dd>
            </div>
            <div>
              <dt>Competitors</dt>
              <dd>
                {profile.competitors.length > 0 ? (
                  <span className="ws-chip-row">
                    {profile.competitors.map((competitor) => (
                      <span key={competitor} className="ws-chip">{competitor}</span>
                    ))}
                  </span>
                ) : (
                  "None captured yet"
                )}
              </dd>
            </div>
          </dl>
          {profile.additionalContext ? (
            <div className="ws-context-note">
              <span className="ws-eyebrow">Additional context</span>
              <p>{profile.additionalContext}</p>
            </div>
          ) : null}
        </section>
      )}

      <section className="ws-card ws-card-research" aria-labelledby="ws-research-card-heading">
        <div className="ws-card-head">
          <div>
            <h2 id="ws-research-card-heading" className="ws-card-title">Evidence-first research</h2>
            <p className="ws-card-subtitle">Project-linked research plans plus the preserved Briefs flow</p>
          </div>
        </div>
        <p className="ws-description">
          Ask the assistant to research your product to create a linked draft, then confirm it in the Research tab for a
          planned multi-agent run with live events and verified evidence. The existing Briefs workspace also remains available.
        </p>
        <div className="ws-card-actions">
          <button type="button" className="ws-button ws-button-primary" onClick={onOpenBriefs}>
            Open briefs workspace
            <Icon name="arrowUpRight" size={14} />
          </button>
        </div>
      </section>

      <section className="ws-card" aria-labelledby="ws-status-heading">
        <div className="ws-card-head">
          <div>
            <h2 id="ws-status-heading" className="ws-card-title">Workspace status</h2>
            <p className="ws-card-subtitle">What is available in this milestone</p>
          </div>
        </div>
        <ul className="ws-status-list">
          <li className="is-done"><Icon name="check" size={14} /> Projects, product profiles and saved conversations</li>
          <li className="is-done"><Icon name="check" size={14} /> Context-aware chat with honest offline fallback</li>
          <li className="is-done"><Icon name="check" size={14} /> Planned multi-agent research from chat with live events</li>
          <li><span className="ws-status-dot" aria-hidden="true" /> Planned next: agent builder and dynamic dashboards</li>
        </ul>
      </section>
    </div>
  );
}
