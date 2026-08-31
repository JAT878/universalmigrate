"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";

const schema = z.object({
  name: z.string().min(1, "Name is required").max(200),
  engine_type: z.enum(["POSTGRES", "MYSQL", "MSSQL"]),
  host: z.string().min(1, "Host is required").regex(/^[A-Za-z0-9._-]+$/, "Invalid host"),
  port: z.coerce.number().int().min(1).max(65535),
  database_name: z.string().min(1, "Database name is required"),
  username: z.string().min(1, "Username is required"),
  password: z.string().optional(),
  ssl_mode: z.enum(["disable", "allow", "prefer", "require", "verify-ca", "verify-full"]),
});

type FormData = z.infer<typeof schema>;

const ENGINE_DEFAULTS: Record<string, Partial<FormData>> = {
  POSTGRES: { port: 5432, ssl_mode: "prefer" },
  MYSQL: { port: 3306, ssl_mode: "prefer" },
  MSSQL: { port: 1433, ssl_mode: "require" },
};

export default function NewConnectionPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors },
  } = useForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: {
      engine_type: "POSTGRES",
      port: 5432,
      ssl_mode: "prefer",
    },
  });

  const engineType = watch("engine_type");

  const handleEngineChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const eng = e.target.value as keyof typeof ENGINE_DEFAULTS;
    setValue("engine_type", eng as any);
    const defaults = ENGINE_DEFAULTS[eng];
    if (defaults?.port) setValue("port", defaults.port);
    if (defaults?.ssl_mode) setValue("ssl_mode", defaults.ssl_mode as any);
  };

  const onSubmit = async (data: FormData) => {
    setLoading(true);
    setError("");
    try {
      // Fetch org id first
      const meRes = await fetch("/api/v1/auth/me", { credentials: "include" });
      const me = await meRes.json();
      const orgId = me.current_organization_id;
      if (!orgId) throw new Error("No organisation found");

      const res = await fetch(`/api/v1/organizations/${orgId}/connections`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
      if (!res.ok) {
        const detail = await res.json().catch(() => ({}));
        throw new Error(detail?.detail || `HTTP ${res.status}`);
      }
      router.push("/connections");
    } catch (err: any) {
      setError(err.message || "Failed to create connection");
    } finally {
      setLoading(false);
    }
  };

  const inputClass =
    "w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500";
  const labelClass = "block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1";
  const errorClass = "text-xs text-red-500 mt-1";

  return (
    <div className="p-6 max-w-2xl mx-auto">
      <div className="mb-6">
        <h1 className="text-2xl font-bold">New Connection</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          Credentials are encrypted at rest and never logged.
        </p>
      </div>

      <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
        {/* Name */}
        <div>
          <label className={labelClass}>Connection Name</label>
          <input {...register("name")} className={inputClass} placeholder="Production Postgres" />
          {errors.name && <p className={errorClass}>{errors.name.message}</p>}
        </div>

        {/* Engine */}
        <div>
          <label className={labelClass}>Database Engine</label>
          <select
            {...register("engine_type")}
            className={inputClass}
            onChange={handleEngineChange}
          >
            <option value="POSTGRES">🐘 PostgreSQL</option>
            <option value="MYSQL">🐬 MySQL</option>
            <option value="MSSQL">🟦 SQL Server</option>
          </select>
        </div>

        {/* Host + Port */}
        <div className="grid grid-cols-3 gap-3">
          <div className="col-span-2">
            <label className={labelClass}>Host</label>
            <input {...register("host")} className={inputClass} placeholder="db.example.com" />
            {errors.host && <p className={errorClass}>{errors.host.message}</p>}
          </div>
          <div>
            <label className={labelClass}>Port</label>
            <input {...register("port")} type="number" className={inputClass} />
            {errors.port && <p className={errorClass}>{errors.port.message}</p>}
          </div>
        </div>

        {/* Database */}
        <div>
          <label className={labelClass}>Database Name</label>
          <input {...register("database_name")} className={inputClass} placeholder="mydb" />
          {errors.database_name && <p className={errorClass}>{errors.database_name.message}</p>}
        </div>

        {/* Username + Password */}
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className={labelClass}>Username</label>
            <input {...register("username")} className={inputClass} autoComplete="off" />
            {errors.username && <p className={errorClass}>{errors.username.message}</p>}
          </div>
          <div>
            <label className={labelClass}>Password</label>
            <input
              {...register("password")}
              type="password"
              className={inputClass}
              autoComplete="new-password"
              placeholder="•••••••••"
            />
          </div>
        </div>

        {/* SSL mode */}
        <div>
          <label className={labelClass}>SSL Mode</label>
          <select {...register("ssl_mode")} className={inputClass}>
            <option value="disable">Disable</option>
            <option value="allow">Allow</option>
            <option value="prefer">Prefer (recommended)</option>
            <option value="require">Require</option>
            <option value="verify-ca">Verify CA</option>
            <option value="verify-full">Verify Full</option>
          </select>
        </div>

        {error && (
          <div className="rounded-lg bg-red-50 dark:bg-red-900/30 border border-red-200 dark:border-red-700 px-4 py-3 text-sm text-red-700 dark:text-red-300">
            {error}
          </div>
        )}

        <div className="flex gap-3 pt-2">
          <button
            type="button"
            onClick={() => router.back()}
            className="px-4 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-800 transition-colors"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={loading}
            className="flex-1 px-4 py-2 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700 disabled:opacity-50 transition-colors"
          >
            {loading ? "Saving…" : "Save Connection"}
          </button>
        </div>
      </form>
    </div>
  );
}
