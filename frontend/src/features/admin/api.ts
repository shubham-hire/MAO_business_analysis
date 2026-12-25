import { getToken, type ApprovalStatus, type UserRole } from "../auth/auth";

export type AdminUser = {
  id: string;
  email: string;
  role: UserRole;
  approvalStatus: ApprovalStatus;
  createdAt: string | null;
};

export type AuditOutcome = "success" | "denied" | "failure";

export type AuditRecord = {
  id: string;
  timestamp: string;
  actorUserId: string | null;
  actorRole: string;
  action: string;
  targetType: string;
  targetId: string | null;
  projectId: string | null;
  outcome: AuditOutcome;
  ipHash: string | null;
  details: Record<string, unknown>;
};

export type AuditFilters = {
  actorUserId?: string;
  action?: string;
  targetType?: string;
  projectId?: string;
  outcome?: string;
  limit?: number;
};

export type UsageSummary = {
  registeredUsers: number;
  pendingUsers: number;
  runsCreated: number;
  auditEvents: number;
};

export type AdminHealth = {
  status: string;
  database: string;
  auditStore: string;
  workerMode: string;
};

export type ReadyzResponse = {
  status: string;
  checks: Record<string, string>;
};

export interface AdminApi {
  listUsers(status?: ApprovalStatus): Promise<AdminUser[]>;
  setUserApproval(userId: string, status: ApprovalStatus): Promise<AdminUser>;
  listAuditLogs(filters?: AuditFilters): Promise<AuditRecord[]>;
  getUsage(): Promise<UsageSummary>;
  getHealth(): Promise<AdminHealth>;
  getReadyz(): Promise<ReadyzResponse>;
  listProjectAuditLogs(projectId: string, limit?: number): Promise<AuditRecord[]>;
}

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit, allowDegradedStatus = false): Promise<T> {
  const token = getToken();
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(init?.headers || {}),
      },
    });
  } catch {
    throw new Error("The API server could not be reached.");
  }
  if (!response.ok && !(allowDegradedStatus && response.status === 503)) {
    if (response.status === 401) throw new Error("Your session expired. Sign in again to continue.");
    if (response.status === 403) throw new Error("Administrator access is required for this view.");
    if (response.status === 429) {
      const retryAfter = response.headers.get("Retry-After");
      throw new Error(retryAfter ? `Rate limit reached. Retry in ${retryAfter}s.` : "Rate limit reached. Please try again shortly.");
    }
    let message = `API request failed (${response.status})`;
    try {
      const body = (await response.json()) as { error?: { message?: string } };
      if (body?.error?.message) message = body.error.message;
    } catch {
      // Keep status fallback.
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

export const httpAdminApi: AdminApi = {
  listUsers(status) {
    const query = status ? `?status=${encodeURIComponent(status)}` : "";
    return request<AdminUser[]>(`/admin/users${query}`);
  },
  setUserApproval(userId, status) {
    return request<AdminUser>(`/admin/users/${encodeURIComponent(userId)}/approval`, {
      method: "POST",
      body: JSON.stringify({ status }),
    });
  },
  listAuditLogs(filters) {
    const params = new URLSearchParams();
    if (filters?.actorUserId) params.set("actor_user_id", filters.actorUserId);
    if (filters?.action) params.set("action", filters.action);
    if (filters?.targetType) params.set("target_type", filters.targetType);
    if (filters?.projectId) params.set("project_id", filters.projectId);
    if (filters?.outcome) params.set("outcome", filters.outcome);
    if (filters?.limit) params.set("limit", String(filters.limit));
    const suffix = params.toString() ? `?${params.toString()}` : "";
    return request<AuditRecord[]>(`/admin/audit-logs${suffix}`);
  },
  getUsage() {
    return request<UsageSummary>("/admin/usage");
  },
  getHealth() {
    return request<AdminHealth>("/admin/health");
  },
  getReadyz() {
    return request<ReadyzResponse>("/readyz", undefined, true);
  },
  listProjectAuditLogs(projectId, limit = 100) {
    return request<AuditRecord[]>(
      `/projects/${encodeURIComponent(projectId)}/audit-logs?limit=${encodeURIComponent(String(limit))}`,
    );
  },
};

export const fixtureAdminApi: AdminApi = {
  async listUsers() {
    throw new Error("Preview mode: admin user management requires the FastAPI backend.");
  },
  async setUserApproval() {
    throw new Error("Preview mode: admin approvals require the FastAPI backend.");
  },
  async listAuditLogs() {
    throw new Error("Preview mode: audit logs require the FastAPI backend.");
  },
  async getUsage() {
    throw new Error("Preview mode: usage metrics require the FastAPI backend.");
  },
  async getHealth() {
    throw new Error("Preview mode: health diagnostics require the FastAPI backend.");
  },
  async getReadyz() {
    throw new Error("Preview mode: readiness checks require the FastAPI backend.");
  },
  async listProjectAuditLogs() {
    throw new Error("Preview mode: project audit logs require the FastAPI backend.");
  },
};

export const adminApi: AdminApi = apiBaseUrl ? httpAdminApi : fixtureAdminApi;
