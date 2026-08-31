"use client";
import { useRouter } from "next/navigation";
import { LogOut, User } from "lucide-react";
import { Button } from "@/components/ui/button";
import { auth } from "@/lib/api";

interface HeaderProps {
  email?: string;
  orgName?: string;
}

export function Header({ email, orgName }: HeaderProps) {
  const router = useRouter();

  async function handleLogout() {
    try {
      await auth.logout();
    } finally {
      router.push("/login");
    }
  }

  return (
    <header className="flex h-16 items-center justify-between border-b border-gray-200 bg-white px-6">
      <div className="text-sm text-gray-500">
        {orgName && <span className="font-medium text-gray-700">{orgName}</span>}
      </div>
      <div className="flex items-center gap-3">
        {email && (
          <div className="flex items-center gap-2 text-sm text-gray-600">
            <User className="h-4 w-4" />
            <span>{email}</span>
          </div>
        )}
        <Button variant="ghost" size="sm" onClick={handleLogout} className="gap-2">
          <LogOut className="h-4 w-4" />
          Sign out
        </Button>
      </div>
    </header>
  );
}
