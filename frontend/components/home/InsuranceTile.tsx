import Image from "next/image";

import type { InsuranceTypeSummary } from "@/lib/api";
import type { InsuranceTypeDisplay } from "@/lib/insurance-types";

interface InsuranceTileProps {
  display: InsuranceTypeDisplay;
  summary: InsuranceTypeSummary | undefined;
}

export function InsuranceTile({ display, summary }: InsuranceTileProps) {
  const Icon = display.icon;

  return (
    <article
      className={`group relative flex min-h-[220px] flex-col justify-end overflow-hidden rounded-2xl bg-linear-to-br p-6 text-white shadow-sm transition-transform duration-300 motion-safe:hover:-translate-y-1 ${display.gradient}`}
    >
      {display.image ? (
        <>
          <Image src={display.image} alt="" fill sizes="(min-width: 1024px) 400px, 100vw" className="object-cover" />
          <div className="absolute inset-0 bg-linear-to-t from-navy/90 via-navy/40 to-transparent" aria-hidden />
        </>
      ) : (
        <div aria-hidden>
          <div className="absolute -top-12 -right-12 size-52 rounded-full bg-white/10" />
          <div className="absolute top-20 right-20 size-24 rounded-full bg-white/5" />
          <div className="absolute -bottom-16 -left-10 size-44 rounded-full bg-black/10" />
          <Icon
            className="absolute top-6 right-6 size-20 text-white/90 transition-transform duration-500 motion-safe:group-hover:scale-110 motion-safe:group-hover:-rotate-6"
            strokeWidth={1.4}
          />
        </div>
      )}

      <div className="relative">
        {summary && (
          <span className="inline-flex rounded-full bg-white/15 px-2.5 py-1 text-xs font-semibold backdrop-blur-sm">
            {summary.policy_count} plans · {summary.customer_count} customers
          </span>
        )}
        <h3 className="mt-3 text-xl font-semibold">{summary?.name ?? `${display.code[0]}${display.code.slice(1).toLowerCase()} Insurance`}</h3>
        {summary?.description ? (
          <p className="mt-1 text-sm text-white/80">{summary.description}</p>
        ) : (
          <div className="mt-2 h-4 w-3/4 animate-pulse rounded bg-white/20" aria-hidden />
        )}
      </div>
    </article>
  );
}
