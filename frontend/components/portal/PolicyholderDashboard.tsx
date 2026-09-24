"use client";

import { useEffect, useRef, useState } from "react";

import { ClaimList } from "@/components/portal/ClaimList";
import { ClaimReport } from "@/components/portal/ClaimReport";
import { CustomerDetails } from "@/components/portal/CustomerDetails";
import { NewClaimDialog } from "@/components/portal/NewClaimDialog";
import { PolicyList } from "@/components/portal/PolicyList";
import { DEFAULT_AGENTS, WorkflowChart } from "@/components/portal/WorkflowChart";
import {
  ApiError,
  getClaimProgress,
  getClaimReport,
  getProfile,
  listClaims,
  type ClaimProgress,
  type ClaimReportResponse,
  type ClaimSummary,
  type Profile,
} from "@/lib/api";

const POLL_INTERVAL_MS = 2500;

function errorMessage(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : "Something went wrong.";
}

export function PolicyholderDashboard() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [claims, setClaims] = useState<ClaimSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [progress, setProgress] = useState<ClaimProgress | null>(null);
  const [report, setReport] = useState<ClaimReportResponse | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [error, setError] = useState("");
  const chartRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    Promise.all([getProfile(), listClaims()])
      .then(([loadedProfile, loadedClaims]) => {
        setProfile(loadedProfile);
        setClaims(loadedClaims);
        setSelectedId((current) => current ?? loadedClaims[0]?.claim_id ?? null);
      })
      .catch((caught) => setError(errorMessage(caught)));
  }, []);

  // Follow the selected claim; poll while its workflow is still running,
  // then load the report once all agents have finished.
  useEffect(() => {
    if (!selectedId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;

    async function load(claimId: string) {
      try {
        const latest = await getClaimProgress(claimId);
        if (cancelled) return;
        setProgress(latest);
        setClaims((current) =>
          current.map((claim) =>
            claim.claim_id === claimId ? { ...claim, workflow_status: latest.workflow_status } : claim,
          ),
        );
        if (latest.workflow_status === "RUNNING") {
          timer = setTimeout(() => load(claimId), POLL_INTERVAL_MS);
          return;
        }
        const finishedReport = await getClaimReport(claimId);
        if (!cancelled) setReport(finishedReport);
      } catch (caught) {
        if (!cancelled) setError(errorMessage(caught));
      }
    }

    load(selectedId);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [selectedId]);

  async function handleSubmitted(claimId: string, policyNo: string) {
    setDialogOpen(false);
    // Show the workflow starting straight away; polling replaces this with the real progress.
    const now = new Date().toISOString();
    setProgress({
      claim_id: claimId,
      policy_no: policyNo,
      workflow_status: "RUNNING",
      created_at: now,
      updated_at: now,
      agents: DEFAULT_AGENTS.map((agent, index) => (index === 0 ? { ...agent, status: "running" } : agent)),
    });
    setSelectedId(claimId);
    if (window.matchMedia("(max-width: 1023px)").matches) {
      chartRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    await listClaims()
      .then(setClaims)
      .catch((caught) => setError(errorMessage(caught)));
  }

  if (error && !profile) {
    return <p role="alert" className="rounded-md bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>;
  }
  if (!profile) {
    return <p className="text-slate-500">Loading your details…</p>;
  }

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <div className="space-y-6 lg:col-span-7">
        {error && <p role="alert" className="rounded-md bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
        <CustomerDetails customer={profile.customer} />
        <ClaimList
          claims={claims}
          selectedId={selectedId}
          onSelect={(claimId) => {
            setProgress(null);
            setSelectedId(claimId);
          }}
          onAddClaim={() => setDialogOpen(true)}
          canAddClaim={profile.policies.length > 0}
        />
        <PolicyList policies={profile.policies} />
      </div>

      <div className="lg:col-span-5">
        <div ref={chartRef} className="scroll-mt-4 lg:sticky lg:top-6">
          <WorkflowChart claim={progress} />
        </div>
      </div>

      {report && report.claim_id === selectedId && (
        <div className="lg:col-span-12">
          <ClaimReport data={report} />
        </div>
      )}

      <NewClaimDialog
        open={dialogOpen}
        policies={profile.policies}
        onClose={() => setDialogOpen(false)}
        onSubmitted={handleSubmitted}
      />
    </div>
  );
}
