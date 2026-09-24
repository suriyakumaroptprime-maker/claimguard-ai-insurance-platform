import Image from "next/image";

import { Logo } from "@/components/brand/Logo";
import type { LoginRoleConfig } from "@/lib/login-roles";

export function BrandPanel({ panel }: { panel: LoginRoleConfig["panel"] }) {
  return (
    <aside className="hidden flex-col bg-navy p-12 lg:flex lg:min-h-screen lg:w-[min(540px,42%)] lg:shrink-0 xl:p-16">
      <Logo />

      <div className="flex flex-1 flex-col justify-center py-12">
        <div className="relative aspect-[412/280] w-full max-w-[412px] overflow-hidden rounded-xl border border-white/10">
          <Image
            src={panel.image}
            alt={panel.imageAlt}
            fill
            sizes="412px"
            loading="eager"
            className="object-cover"
          />
          <span className="absolute top-1/2 left-1/2 flex -translate-x-1/2 -translate-y-1/2 items-center gap-2 rounded-full bg-navy/90 px-4 py-1.5 text-[13px] font-semibold whitespace-nowrap text-white">
            <span className="size-1.5 rounded-full bg-brand" aria-hidden />
            {panel.badge}
          </span>
        </div>

        <h2 className="mt-8 text-2xl text-white">{panel.title}</h2>
        <p className="mt-3 max-w-[412px] text-sm leading-relaxed text-slate-400">
          {panel.description}
        </p>
      </div>

      <p className="max-w-[380px] text-xs text-slate-400">
        Secure biometric protocols &amp; cryptographic audits active on this gateway node.
        ISO-27001 Certified.
      </p>
    </aside>
  );
}
