/**
 * API client — all requests go through Next.js rewrites → FastAPI.
 * Cookies are sent automatically (credentials: 'include').
 */
const BASE = "/api/v1";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...init?.headers },
    ...init,
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw Object.assign(new Error(err.detail ?? "Request failed"), {
      status: res.status,
      detail: err.detail,
    });
  }

  if (res.status === 204) return undefined as T;
  return res.json();
}

// ── Auth ─────────────────────────────────────────────────────────────────────

export const auth = {
  register: (body: { email: string; password: string; organization_name: string }) =>
    request("/auth/register", { method: "POST", body: JSON.stringify(body) }),

  login: (body: { email: string; password: string }) =>
    request("/auth/login", { method: "POST", body: JSON.stringify(body) }),

  logout: () => request("/auth/logout", { method: "POST" }),

  me: () => request<{ user: import("@/types").User; current_organization_id: string | null }>("/auth/me"),
};

// ── Organizations ─────────────────────────────────────────────────────────────

export const organizations = {
  list: () => request<import("@/types").Membership[]>("/organizations"),
  get: (orgId: string) => request<import("@/types").Organization>(`/organizations/${orgId}`),
};

// ── Projects ──────────────────────────────────────────────────────────────────

export const projects = {
  list: (orgId: string, status?: string) =>
    request<import("@/types").Project[]>(
      `/organizations/${orgId}/projects${status ? `?status_filter=${status}` : ""}`
    ),

  get: (orgId: string, projectId: string) =>
    request<import("@/types").Project>(`/organizations/${orgId}/projects/${projectId}`),

  create: (orgId: string, body: { name: string; description?: string; ttl_days?: number }) =>
    request<import("@/types").Project>(`/organizations/${orgId}/projects`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  update: (orgId: string, projectId: string, body: Partial<{ name: string; description: string; ttl_days: number }>) =>
    request<import("@/types").Project>(`/organizations/${orgId}/projects/${projectId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  delete: (orgId: string, projectId: string) =>
    request<void>(`/organizations/${orgId}/projects/${projectId}`, { method: "DELETE" }),
};

// ── Audit ─────────────────────────────────────────────────────────────────────

export const auditLog = {
  list: (orgId: string, params?: { project_id?: string; action?: string; page?: number }) => {
    const qs = new URLSearchParams();
    if (params?.project_id) qs.set("project_id", params.project_id);
    if (params?.action) qs.set("action", params.action);
    if (params?.page) qs.set("page", String(params.page));
    return request<import("@/types").AuditEvent[]>(
      `/organizations/${orgId}/audit${qs.toString() ? `?${qs}` : ""}`
    );
  },
};
