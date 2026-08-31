import Link from "next/link";
import { api } from "@/lib/api";
import { headers } from "next/headers";

async function getConnections(orgId: string) {
  try {
    const cookieHeader = headers().get("cookie") || "";
    const res = await fetch(
      `${process.env.API_INTERNAL_URL || "http://api:8000"}/api/v1/organizations/${orgId}/connections`,
      { headers: { cookie: cookieHeader }, cache: "no-store" }
    );
    if (!res.ok) return [];
    return res.json();
  } catch {
    return [];
  }
}

async function getMe() {
  try {
    const cookieHeader = headers().get("cookie") || "";
    const res = await fetch(
      `${process.env.API_INTERNAL_URL || "http://api:8000"}/api/v1/auth/me`,
      { headers: { cookie: cookieHeader }, cache: "no-store" }
    );
    if (!res.ok) return null;
    return res.json();
  } catch {
    return null;
  }
}

const ENGINE_BADGE: Record<string, string> = {
  POSTGRES: "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200",
  MYSQL: "bg-orange-100 text-orange-800 dark:bg-orange-900 dark:text-orange-200",
  MSSQL: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200",
};

export default async function ConnectionsPage() {
  const me = await getMe();
  const orgId = me?.current_organization_id;
  const connections = orgId ? await getConnections(orgId) : [];

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold">Connections</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            Stored database connections for migrations
          </p>
        </div>
        <Link
          href="/connections/new"
          className="inline-flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700 transition-colors"
        >
          + New Connection
        </Link>
      </div>

      {connections.length === 0 ? (
        <div className="border border-dashed border-gray-300 dark:border-gray-700 rounded-xl p-12 text-center">
          <p className="text-gray-500 dark:text-gray-400 mb-4">No connections yet</p>
          <Link
            href="/connections/new"
            className="text-indigo-600 dark:text-indigo-400 hover:underline text-sm font-medium"
          >
            Add your first database connection →
          </Link>
        </div>
      ) : (
        <div className="grid gap-4">
          {connections.map((conn: any) => (
            <div
              key={conn.id}
              className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-xl p-5 flex items-center justify-between"
            >
              <div className="flex items-center gap-4">
                <div className="w-10 h-10 rounded-lg bg-gray-100 dark:bg-gray-700 flex items-center justify-center text-lg">
                  {conn.engine_type === "POSTGRES" ? "🐘" : conn.engine_type === "MYSQL" ? "🐬" : "🟦"}
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold">{conn.name}</span>
                    <span
                      className={`text-xs px-2 py-0.5 rounded-full font-medium ${ENGINE_BADGE[conn.engine_type] ?? "bg-gray-100 text-gray-600"}`}
                    >
                      {conn.engine_type}
                    </span>
                    {conn.last_test_ok !== null && (
                      <span
                        className={`text-xs px-2 py-0.5 rounded-full ${conn.last_test_ok ? "bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300" : "bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300"}`}
                      >
                        {conn.last_test_ok ? "✓ reachable" : "✗ unreachable"}
                      </span>
                    )}
                  </div>
                  <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
                    {conn.username}@{conn.host}:{conn.port}/{conn.database_name}
                  </p>
                </div>
              </div>
              <div className="text-right text-xs text-gray-400">
                {conn.tested_at
                  ? `Tested ${new Date(conn.tested_at).toLocaleDateString()}`
                  : "Not tested yet"}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
