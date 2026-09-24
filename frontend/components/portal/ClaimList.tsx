import { FilePlus2 } from "lucide-react";

import type { ClaimSummary } from "@/lib/api";
import { formatDateTime, WORKFLOW_STATUS_LABEL } from "@/lib/format";

interface ClaimListProps {
  claims: ClaimSummary[];
  selectedId: string | null;
  onSelect: (claimId: string) => void;
  onAddClaim: () => void;
  canAddClaim: boolean;
}

export function ClaimList({ claims, selectedId, onSelect, onAddClaim, canAddClaim }: ClaimListProps) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-navy">Your claims</h2>
        <button
          type="button"
          onClick={onAddClaim}
          disabled={!canAddClaim}
          className="inline-flex items-center gap-2 rounded-md bg-navy px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-hover focus-visible:ring-3 focus-visible:ring-teal-600/40 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60"
        >
          <FilePlus2 className="size-4" aria-hidden />
          Add claim
        </button>
      </div>

      {claims.length === 0 ? (
        <p className="mt-4 text-sm text-slate-500">You have not submitted any claims yet.</p>
      ) : (
        <ul className="mt-4 space-y-2">
          {claims.map((claim) => {
            const status = WORKFLOW_STATUS_LABEL[claim.workflow_status];
            const selected = claim.claim_id === selectedId;
            return (
              <li key={claim.claim_id}>
                <button
                  type="button"
                  onClick={() => onSelect(claim.claim_id)}
                  aria-pressed={selected}
                  className={`flex w-full flex-wrap items-center justify-between gap-2 rounded-lg border px-4 py-3 text-left transition-colors focus-visible:ring-2 focus-visible:ring-teal-600 focus-visible:outline-none ${
                    selected ? "border-teal-600 bg-teal-50/50" : "border-slate-200 hover:border-slate-300"
                  }`}
                >
                  <span>
                    <span className="block font-mono text-sm font-semibold text-navy">
                      {claim.claim_id.slice(0, 8).toUpperCase()}
                    </span>
                    <span className="text-xs text-slate-500">
                      {claim.policy_no} · {formatDateTime(claim.created_at)}
                    </span>
                  </span>
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${status.tone}`}>
                    {status.label}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
