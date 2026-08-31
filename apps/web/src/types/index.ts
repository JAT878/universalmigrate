export interface User {
  id: string;
  email: string;
  is_active: boolean;
  created_at: string;
}

export interface Organization {
  id: string;
  name: string;
  slug: string;
  created_at: string;
}

export interface Membership {
  organization: Organization;
  role: string;
}

export interface Project {
  id: string;
  organization_id: string;
  name: string;
  description: string | null;
  status: ProjectStatus;
  ttl_days: number;
  expires_at: string | null;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export type ProjectStatus =
  | "CREATED"
  | "CONFIGURING"
  | "VALIDATING"
  | "READY"
  | "RUNNING"
  | "VERIFYING"
  | "COMPLETED"
  | "VALIDATION_FAILED"
  | "MIGRATION_FAILED"
  | "VERIFICATION_FAILED"
  | "CANCELLED"
  | "EXPIRED";

export interface AuditEvent {
  id: string;
  timestamp: string;
  organization_id: string | null;
  user_id: string | null;
  project_id: string | null;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  result: string;
  source_ip: string | null;
  metadata: Record<string, unknown> | null;
}

export interface ApiError {
  detail: string;
}
