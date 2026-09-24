import Link from "next/link";
import { ArrowRight } from "lucide-react";

import { Logo } from "@/components/brand/Logo";
import { InsuranceOverview } from "@/components/home/InsuranceOverview";
import { LOGIN_ROLE_CONFIG, LOGIN_ROLES } from "@/lib/login-roles";

export default function Home() {
  return (
    <main className="min-h-screen bg-slate-100">
      <header className="bg-navy px-6 py-5 sm:px-12">
        <Logo />
      </header>

      <div className="mx-auto max-w-6xl px-6 py-12">
        <h1 className="text-2xl font-bold tracking-tight text-navy">Sign in</h1>
        <p className="mt-1 text-slate-500">Choose your portal.</p>
        <div className="mt-6 grid gap-5 sm:grid-cols-3">
          {LOGIN_ROLES.map((role) => (
            <Link
              key={role}
              href={`/login/${role}`}
              className="flex items-center justify-between rounded-xl border border-slate-200 bg-white p-6 font-semibold text-navy transition-colors hover:border-teal-600 focus-visible:ring-2 focus-visible:ring-teal-600 focus-visible:outline-none"
            >
              {LOGIN_ROLE_CONFIG[role].title}
              <ArrowRight className="size-4 text-teal-600" aria-hidden />
            </Link>
          ))}
        </div>

        <InsuranceOverview />
      </div>
    </main>
  );
}
