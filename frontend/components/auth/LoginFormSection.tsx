import Link from "next/link";
import { ArrowLeft, ShieldCheck } from "lucide-react";

import { LoginForm } from "@/components/auth/LoginForm";
import type { LoginRole, LoginRoleConfig } from "@/lib/login-roles";

export function LoginFormSection({ role, config }: { role: LoginRole; config: LoginRoleConfig }) {
  return (
    <section className="flex flex-1 flex-col px-6 py-8 sm:px-10 lg:px-[100px] lg:pt-20 lg:pb-20">
      <Link
        href="/"
        className="inline-flex w-fit items-center gap-2 text-[15px] font-medium text-teal-600 hover:text-teal-700 focus-visible:underline focus-visible:outline-none"
      >
        <ArrowLeft className="size-4" aria-hidden />
        Return to Overview Control Center
      </Link>

      <div className="flex flex-1 flex-col justify-center py-12">
        <div className="w-full max-w-[480px]">
          <h1 className="text-[32px] leading-[1.1] font-bold tracking-tight text-navy sm:text-[40px]">
            {config.title}
          </h1>
          <p className="mt-2.5 text-base leading-6 text-slate-500">{config.subtitle}</p>

          <LoginForm role={role} identifier={config.identifier} passwordHelp={config.passwordHelp} />

          <p className="mt-4 flex items-center gap-2 rounded-md bg-teal-50 px-4 py-2.5 text-xs text-teal-600">
            <ShieldCheck className="size-4 shrink-0" aria-hidden />
            Session protected by end-to-end security token encryption.
          </p>
        </div>
      </div>

      <p className="text-xs text-slate-500">
        Need immediate gateway setup assistance?{" "}
        <a href="#" className="font-semibold text-teal-600 hover:text-teal-700">
          Contact Cloud Ops
        </a>
      </p>
    </section>
  );
}
