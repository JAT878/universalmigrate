import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";

async function getMe() {
  const cookieStore = cookies();
  const token = cookieStore.get("access_token");
  if (!token) return null;

  try {
    const res = await fetch(
      `${process.env.API_INTERNAL_URL || "http://api:8000"}/api/v1/auth/me`,
      {
        headers: { Cookie: `access_token=${token.value}` },
        cache: "no-store",
      }
    );
    if (!res.ok) return null;
    return res.json();
  } catch {
    return null;
  }
}

async function getOrg(orgId: string, token: string) {
  try {
    const res = await fetch(
      `${process.env.API_INTERNAL_URL || "http://api:8000"}/api/v1/organizations/${orgId}`,
      {
        headers: { Cookie: `access_token=${token}` },
        cache: "no-store",
      }
    );
    if (!res.ok) return null;
    return res.json();
  } catch {
    return null;
  }
}

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const cookieStore = cookies();
  const token = cookieStore.get("access_token");
  if (!token) redirect("/login");

  const me = await getMe();
  if (!me) redirect("/login");

  const org = me.current_organization_id
    ? await getOrg(me.current_organization_id, token.value)
    : null;

  return (
    <div className="flex h-screen overflow-hidden bg-gray-50">
      <Sidebar />
      <div className="flex flex-1 flex-col overflow-hidden">
        <Header email={me.user?.email} orgName={org?.name} />
        <main className="flex-1 overflow-auto p-6">{children}</main>
      </div>
    </div>
  );
}
