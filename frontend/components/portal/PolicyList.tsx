import { Car, HeartPulse, Home, Plane, ShieldCheck } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import type { Policy } from "@/lib/api";
import { formatDate } from "@/lib/format";

const TYPE_ICON: Record<string, LucideIcon> = { MOTOR: Car, HEALTH: HeartPulse, HOME: Home, TRAVEL: Plane };

export function PolicyList({ policies }: { policies: Policy[] }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6">
      <h2 className="text-lg font-semibold text-navy">Your policies</h2>
      {policies.length === 0 && <p className="mt-3 text-sm text-slate-500">No policies are linked to your account.</p>}
      <ul className="mt-4 space-y-3">
        {policies.map((policy) => {
          const Icon = TYPE_ICON[policy.insurance_type_code] ?? ShieldCheck;
          return (
            <li key={policy.policy_no} className="rounded-lg border border-slate-200 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <Icon className="mt-0.5 size-5 shrink-0 text-teal-600" aria-hidden />
                  <div>
                    <p className="font-semibold text-navy">{policy.policy_name}</p>
                    <p className="text-sm text-slate-500">
                      {policy.policy_no} · {policy.insurance_type_code}
                    </p>
                  </div>
                </div>
                <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                  {policy.policy_status}
                </span>
              </div>
              <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
                <div>
                  <dt className="text-xs text-slate-500">Sum insured</dt>
                  <dd className="font-medium text-navy">{policy.sum_insured}</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">Premium</dt>
                  <dd className="font-medium text-navy">{policy.premium}</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">Valid</dt>
                  <dd className="font-medium text-navy">
                    {formatDate(policy.policy_start_date)} – {formatDate(policy.policy_end_date)}
                  </dd>
                </div>
              </dl>
              {policy.coverage_summary && <p className="mt-3 text-sm text-slate-600">{policy.coverage_summary}</p>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
