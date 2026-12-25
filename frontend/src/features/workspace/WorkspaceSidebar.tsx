import { getUserInitials, type UserRole } from "../auth/auth";
import { Icon } from "../../components/Icon";
import type { Project } from "./api";

type WorkspaceSidebarProps = {
  projects: Project[];
  selectedProjectId?: string;
  loading: boolean;
  navigationDisabled?: boolean;
  userEmail?: string;
  userRole?: UserRole;
  onSelectProject: (projectId: string) => void;
  onNewProject: () => void;
  onOpenBriefs: () => void;
  onOpenAdmin?: () => void;
  onLogout?: () => void;
};

export function WorkspaceSidebar({
  projects,
  selectedProjectId,
  loading,
  navigationDisabled = false,
  userEmail,
  userRole = "user",
  onSelectProject,
  onNewProject,
  onOpenBriefs,
  onOpenAdmin,
  onLogout,
}: WorkspaceSidebarProps) {
  const initials = getUserInitials(userEmail);

  return (
    <aside className="ws-sidebar" aria-label="Workspace navigation">
      <div className="ws-brand">
        <span className="ws-brand-mark" aria-hidden="true">TR</span>
        <div>
          <strong>Tracer</strong>
          <span>Product workspace</span>
        </div>
      </div>

      <section className="ws-sidebar-section" aria-labelledby="ws-projects-heading">
        <div className="ws-section-head">
          <h2 id="ws-projects-heading" className="ws-section-title">Projects</h2>
          <span className="ws-count">{projects.length}</span>
        </div>
        {loading ? (
          <p className="ws-sidebar-note">Loading projects…</p>
        ) : projects.length === 0 ? (
          <p className="ws-sidebar-note">No projects yet. Create one to save a product profile and chat about it.</p>
        ) : (
          <nav className="ws-project-list" aria-label="Projects">
            {projects.map((project) => {
              const active = project.id === selectedProjectId;
              return (
                <button
                  key={project.id}
                  type="button"
                  className={`ws-project-link${active ? " is-active" : ""}`}
                  aria-current={active ? "true" : undefined}
                  disabled={navigationDisabled}
                  onClick={() => onSelectProject(project.id)}
                >
                  <span className="ws-project-link-name">{project.name}</span>
                  <span className="ws-project-link-meta">
                    {project.productProfile.productName || project.productProfile.region || "Product profile saved"}
                  </span>
                </button>
              );
            })}
          </nav>
        )}
        <button
          type="button"
          className="ws-button ws-button-block"
          onClick={onNewProject}
          disabled={navigationDisabled}
        >
          <Icon name="plus" size={14} />
          <span>New project</span>
        </button>
      </section>

      <section className="ws-sidebar-section" aria-labelledby="ws-research-heading">
        <h2 id="ws-research-heading" className="ws-section-title">Research</h2>
        <button type="button" className="ws-sidebar-link" onClick={onOpenBriefs}>
          <span>Open briefs workspace</span>
          <Icon name="arrowUpRight" size={14} />
        </button>
        <p className="ws-sidebar-note">
          The existing evidence-first research run flow stays available in Briefs.
        </p>
        {userRole === "admin" && onOpenAdmin ? (
          <button type="button" className="ws-sidebar-link" onClick={onOpenAdmin}>
            <span>Admin console</span>
            <Icon name="arrowUpRight" size={14} />
          </button>
        ) : null}
      </section>

      <footer className="ws-sidebar-footer">
        <span className="ws-avatar" aria-hidden="true">{initials}</span>
        <span className="ws-account-email" title={userEmail}>{userEmail || "Preview mode"}</span>
        {onLogout ? (
          <button type="button" className="ws-button ws-button-small" onClick={onLogout}>
            Sign out
          </button>
        ) : null}
      </footer>
    </aside>
  );
}
