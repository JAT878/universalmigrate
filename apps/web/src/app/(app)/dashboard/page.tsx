import { cookies } from "next/headers";
import Link from "next/link";
import { FolderPlus, ArrowRight, CheckCircle2, AlertCircle, Clock, PlayCircle } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import type { Project } from "@/types";
import { formatDate, daysUntil } from "@/lib/utils";

async function getProjects(orgId: string, token: string): Promise<Project[]> {
  try {
    const res = await fetch(
      `${process.env.API_INTERNAL_URL || "http://api:8000"}/api/v1/organizations/${orgId}/projects`,
      { headers: { Cookie: `access_token=${token}` }, cache: "no-store" }
    );
    return res.ok ? res.json() : [];
  } catch {
    return [];
  }
}

async function getOrgId(token: string): Promise<string | null> {
  try {
    const res = await fetch(
      `${process.env.API_INTERNAL_URL || "http://api:8000"}/api/v1/auth/me`,
      { headers: { Cookie: `access_token=${token}` }, cache: "no-store" }
    );
    if (!res.ok) return null;
    const data = await res.json();
    return data.current_organization_id;
  } catch {
    return null;
  }
}

function statusVariant(status: string) {
  if (status === "COMPLETED") return "success";
  if (["RUNNING", "VERIFYING"].includes(status)) return "default";
  if (status.includes("FAILED") || status === "EXPIRED") return "destructive";
  if (status === "CANCELLED") return "secondary";
  return "outline";
}

function StatusStat({ label, count, icon: Icon, color }: {
  label: string; count: number; icon: any; color: string;
}) {
  return (
    <Card>
      <CardContent className="flex items-center gap-4 p-6">
        <div className={`rounded-lg p-3 ${color}`}>
          <Icon className="h-5 w-5" />
        </div>
        <div>
          <p className="text-2xl font-bold">{count}</p>
          <p className="text-sm text-gray-500">{label}</p>
        </div>
      </CardContent>
    </Card>
  );
}

export default async function DashboardPage() {
  const cookieStore = cookies();
  const token = cookieStore.get("access_token")?.value ?? "";
  const orgId = await getOrgId(token);
  const allProjects = orgId ? await getProjects(orgId, token) : [];

  const running = allProjects.filter((p) => ["RUNNING", "VERIFYING"].includes(p.status));
  const completed = allProjects.filter((p) => p.status === "COMPLETED");
  const failed = allProjects.filter((p) => p.status.includes("FAILED"));
  const recent = [...allProjects].slice(0, 5);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
          <p className="text-sm text-gray-500 mt-1">Overview of your migration projects</p>
        </div>
        <Button asChild>
          <Link href="/projects/new" className="gap-2">
            <FolderPlus className="h-4 w-4" />
            New project
          </Link>
        </Button>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatusStat label="Total projects" count={allProjects.length} icon={Clock} color="bg-blue-50 text-blue-600" />
        <StatusStat label="Running" count={running.length} icon={PlayCircle} color="bg-green-50 text-green-600" />
        <StatusStat label="Completed" count={completed.length} icon={CheckCircle2} color="bg-gray-50 text-gray-600" />
        <StatusStat label="Failed" count={failed.length} icon={AlertCircle} color="bg-red-50 text-red-600" />
      </div>

      {/* Recent projects */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle>Recent projects</CardTitle>
            <CardDescription>Your latest migration workspaces</CardDescription>
          </div>
          <Button variant="ghost" size="sm" asChild>
            <Link href="/projects" className="gap-1 text-blue-600">
              View all <ArrowRight className="h-4 w-4" />
            </Link>
          </Button>
        </CardHeader>
        <CardContent>
          {recent.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-12 text-center">
              <FolderPlus className="h-12 w-12 text-gray-300 mb-4" />
              <p className="text-gray-500 font-medium">No projects yet</p>
              <p className="text-sm text-gray-400 mt-1 mb-4">
                Create your first migration project to get started.
              </p>
              <Button asChild>
                <Link href="/projects/new">Create project</Link>
              </Button>
            </div>
          ) : (
            <div className="divide-y divide-gray-100">
              {recent.map((project) => {
                const days = daysUntil(project.expires_at);
                return (
                  <Link
                    key={project.id}
                    href={`/projects/${project.id}`}
                    className="flex items-center justify-between py-3 hover:bg-gray-50 -mx-2 px-2 rounded-md transition-colors"
                  >
                    <div className="min-w-0">
                      <p className="font-medium text-gray-900 truncate">{project.name}</p>
                      <p className="text-xs text-gray-400 mt-0.5">
                        Created {formatDate(project.created_at)}
                        {days !== null && days > 0 && ` · expires in ${days}d`}
                        {days !== null && days <= 0 && " · expired"}
                      </p>
                    </div>
                    <Badge variant={statusVariant(project.status) as any}>
                      {project.status.replace(/_/g, " ")}
                    </Badge>
                  </Link>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
