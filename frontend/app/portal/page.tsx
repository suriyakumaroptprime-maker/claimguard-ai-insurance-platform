"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { AdminDashboards } from "@/components/admin/AdminDashboards";
import { PolicyholderDashboard } from "@/components/portal/PolicyholderDashboard";
import { PortalHeader } from "@/components/portal/PortalHeader";
import { ApiError, getCurrentUser, logout, type CurrentUser } from "@/lib/api";
import { LOGIN_ROLE_CONFIG } from "@/lib/login-roles";

function StaffWelcome({ user }: { user: CurrentUser }) {
  return (
    <section className="mx-auto max-w-3xl rounded-xl border border-slate-200 bg-white p-8">
      <p className="text-xs font-bold tracking-wide text-teal-600 uppercase">
        {LOGIN_ROLE_CONFIG[user.role].panel.badge}
      </p>
      <h1 className="mt-2 text-3xl font-bold tracking-tight text-navy">Welcome, {user.full_name}</h1>
      <dl className="mt-6 grid gap-4 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-slate-500">Username</dt>
          <dd className="mt-1 font-medium break-all text-navy">{user.username}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Role</dt>
          <dd className="mt-1 font-medium text-navy capitalize">{user.role}</dd>
        </div>
      </dl>
    </section>
  );
}

export default function PortalPage() {
  const router = useRouter();
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getCurrentUser()
      .then(setUser)
      .catch((caught) => {
        if (caught instanceof ApiError && caught.status === 401) {
          router.replace("/");
        } else {
          setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
        }
      });
  }, [router]);

  async function handleSignOut() {
    await logout().catch(() => undefined);
    router.replace("/");
  }

  return (
    <main className="min-h-screen bg-slate-100">
      <PortalHeader onSignOut={user ? handleSignOut : undefined} />
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-12">
        {error && <p role="alert" className="rounded-md bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
        {!user && !error && <p className="text-slate-500">Loading your session…</p>}
        {user?.role === "policyholder" && <PolicyholderDashboard />}
        {user?.role === "admin" && <AdminDashboards fullName={user.full_name} />}
        {user?.role === "executive" && <StaffWelcome user={user} />}
      </div>
    </main>
  );
}
