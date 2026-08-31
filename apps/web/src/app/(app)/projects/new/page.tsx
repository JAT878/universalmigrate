"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ArrowLeft, Loader2 } from "lucide-react";
import Link from "next/link";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { auth, projects } from "@/lib/api";

const schema = z.object({
  name: z.string().min(2, "Name must be at least 2 characters").max(255),
  description: z.string().optional(),
  ttl_days: z.coerce.number().int().min(1).max(365).default(30),
});

type FormData = z.infer<typeof schema>;

export default function NewProjectPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: { ttl_days: 30 },
  });

  async function onSubmit(data: FormData) {
    setError(null);
    try {
      const me = await auth.me();
      if (!me.current_organization_id) {
        setError("No organization found. Please contact support.");
        return;
      }
      const project = await projects.create(me.current_organization_id, {
        name: data.name,
        description: data.description || undefined,
        ttl_days: data.ttl_days,
      });
      router.push(`/projects`);
      router.refresh();
    } catch (e: any) {
      setError(e.detail ?? "Failed to create project");
    }
  }

  return (
    <div className="mx-auto max-w-xl space-y-6">
      <div className="flex items-center gap-3">
        <Button variant="ghost" size="sm" asChild>
          <Link href="/projects" className="gap-2">
            <ArrowLeft className="h-4 w-4" />
            Back
          </Link>
        </Button>
        <div>
          <h1 className="text-2xl font-bold text-gray-900">New project</h1>
          <p className="text-sm text-gray-500 mt-0.5">Create a migration workspace</p>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Project details</CardTitle>
          <CardDescription>
            A project is a temporary workspace. It expires automatically after the TTL you configure.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
            <div className="space-y-1.5">
              <Label htmlFor="name">Project name *</Label>
              <Input
                id="name"
                placeholder="e.g. Prod PG → MySQL Migration"
                {...register("name")}
              />
              {errors.name && <p className="text-xs text-red-600">{errors.name.message}</p>}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="description">Description</Label>
              <textarea
                id="description"
                rows={3}
                placeholder="Optional — describe the source, destination, and goal."
                className="flex w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm placeholder:text-gray-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 resize-none"
                {...register("description")}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="ttl">Project lifetime (days) *</Label>
              <Input
                id="ttl"
                type="number"
                min={1}
                max={365}
                {...register("ttl_days")}
              />
              <p className="text-xs text-gray-400">
                The project and any associated workers are automatically destroyed after this many days.
              </p>
              {errors.ttl_days && <p className="text-xs text-red-600">{errors.ttl_days.message}</p>}
            </div>

            {error && (
              <p className="text-sm text-red-600 bg-red-50 p-3 rounded-md">{error}</p>
            )}

            <div className="flex gap-3 pt-2">
              <Button type="submit" disabled={isSubmitting}>
                {isSubmitting && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                Create project
              </Button>
              <Button variant="outline" type="button" asChild>
                <Link href="/projects">Cancel</Link>
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Phase callout */}
      <div className="rounded-lg border border-blue-100 bg-blue-50 p-4 text-sm text-blue-700">
        <strong>Phase 0</strong> — Projects are created and tracked here. Source/destination
        connections, schema discovery and mapping will be added in subsequent phases.
      </div>
    </div>
  );
}
