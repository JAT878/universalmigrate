import { cookies } from "next/headers";
import Link from "next/link";
import { FolderPlus } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import type { Project } from "@/types";
import { formatDate, daysUntil } from "@/lib/utils";

async function getData(token: string) {
  const apiBase = process.env.API_INTERNAL_URL || "http://api:8000";
  const headers = { Cookie: `access_token=${token}` };

  const meRes = await fetch(`${apiBase}/api/v1/auth/me`, { headers, cache: "no-store" });
  if (!meRes.ok) return { projects: [], orgId: null };
  const me = await meRes.json();
  const orgId: string = me.current_organization_id;
  if (!orgId) return { projects: [], orgId: null };

  const projRes = await fetch(`${apiBase}/api/v1/organizations/${orgId}/projects`, { headers, cache: "no-store" });
  const projects: Project[] = projRes.ok ? await projRes.json() : [];
  return { projects, orgId };
}

function statusVariant(status: string) {
  if (status === "COMPLETED") return "success";
  if (["RUNNING", "VERIFYING"].includes(status)) return "default";
  if (status.includes("FAILED") || status === "EXPIRED") return "destructive";
  return "outline";
}

export default async function ProjectsPage() {
  const token = cookies().get("access_token")?.value ?? "";
  const { projects } = await getData(token);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Projects</h1>
          <p className="text-sm text-gray-500 mt-1">All migration workspaces for your organization</p>
        </div>
        <Button asChild>
          <Link href="/projects/new" className="gap-2">
            <FolderPlus className="h-4 w-4" />
            New project
          </Link>
        </Button>
      </div>

      {projects.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-20 text-center">
            <FolderPlus className="h-16 w-16 text-gray-200 mb-6" />
            <h3 className="text-lg font-semibold text-gray-700 mb-2">No projects yet</h3>
            <p className="text-gray-400 mb-6 max-w-sm">
              A project is a temporary migration workspace. Create one to connect your source and
              destination databases, map the schema, and run the migration.
            </p>
            <Button asChild>
              <Link href="/projects/new">Create your first project</Link>
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((project) => {
            const days = daysUntil(project.expires_at);
            return (
              <Link key={project.id} href={`/projects/${project.id}`}>
                <Card className="h-full transition-shadow hover:shadow-md cursor-pointer">
                  <CardHeader className="pb-3">
                    <div className="flex items-start justify-between gap-2">
                      <CardTitle className="text-base leading-snug">{project.name}</CardTitle>
                      <Badge variant={statusVariant(project.status) as any} className="shrink-0">
                        {project.status.replace(/_/g, " ")}
                      </Badge>
                    </div>
                    {project.description && (
                      <CardDescription className="line-clamp-2">{project.description}</CardDescription>
                    )}
                  </CardHeader>
                  <CardContent>
                    <p className="text-xs text-gray-400">
                      Created {formatDate(project.created_at)}
                    </p>
                    {days !== null && (
                      <p className={`text-xs mt-0.5 ${days <= 3 ? "text-red-500" : "text-gray-400"}`}>
                        {days > 0 ? `Expires in ${days} day${days === 1 ? "" : "s"}` : "Expired"}
                      </p>
                    )}
                  </CardContent>
                </Card>
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}
