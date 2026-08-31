import { cookies } from "next/headers";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import type { AuditEvent } from "@/types";
import { formatDateTime } from "@/lib/utils";

async function getData(token: string) {
  const apiBase = process.env.API_INTERNAL_URL || "http://api:8000";
  const headers = { Cookie: `access_token=${token}` };
  const meRes = await fetch(`${apiBase}/api/v1/auth/me`, { headers, cache: "no-store" });
  if (!meRes.ok) return [];
  const { current_organization_id } = await meRes.json();
  if (!current_organization_id) return [];
  const res = await fetch(`${apiBase}/api/v1/organizations/${current_organization_id}/audit`, { headers, cache: "no-store" });
  return res.ok ? (res.json() as Promise<AuditEvent[]>) : [];
}

export default async function AuditPage() {
  const token = cookies().get("access_token")?.value ?? "";
  const events = await getData(token);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Audit Log</h1>
        <p className="text-sm text-gray-500 mt-1">Immutable record of all actions in your organization</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Recent events</CardTitle>
          <CardDescription>Last 50 events, newest first</CardDescription>
        </CardHeader>
        <CardContent>
          {events.length === 0 ? (
            <p className="text-center text-gray-400 py-12">No events recorded yet</p>
          ) : (
            <div className="divide-y divide-gray-100">
              {events.map((e) => (
                <div key={e.id} className="py-3 flex items-start justify-between gap-4">
                  <div className="min-w-0">
                    <p className="font-mono text-sm font-medium text-gray-900">{e.action}</p>
                    <p className="text-xs text-gray-400 mt-0.5">
                      {formatDateTime(e.timestamp)}
                      {e.source_ip && ` · ${e.source_ip}`}
                      {e.resource_type && ` · ${e.resource_type}`}
                    </p>
                  </div>
                  <Badge variant={e.result === "SUCCESS" ? "success" : "destructive"}>
                    {e.result}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
