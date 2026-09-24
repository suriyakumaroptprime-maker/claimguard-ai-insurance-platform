import { Check, Clock, Loader2, MinusCircle, XCircle } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import type { AgentProgress, AgentStatus, ClaimProgress } from "@/lib/api";
import { WORKFLOW_STATUS_LABEL } from "@/lib/format";

// Shown before any claim is selected.
export const DEFAULT_AGENTS: AgentProgress[] = [
  { key: "ingestion", name: "Ingestion", description: "Verifies the customer and policy", status: "pending" },
  { key: "document_understanding", name: "Document Understanding", description: "Reads the claim documents", status: "pending" },
  { key: "policy_verification", name: "Policy Verification", description: "Checks the claim against the policy wording", status: "pending" },
  { key: "fraud_detection", name: "Fraud Detection", description: "Screens whether extra investigation is needed", status: "pending" },
  { key: "claim_evaluation", name: "Claim Evaluation", description: "Calculates the recommended payable amount", status: "pending" },
  { key: "human_approval", name: "Human Approval", description: "A claims reviewer makes the final decision", status: "pending" },
];

const FINISHED: AgentStatus[] = ["completed", "skipped", "waiting", "failed"];

const STATUS_STYLE: Record<AgentStatus, { label: string; icon: LucideIcon; card: string; badge: string; step: string }> = {
  pending: {
    label: "Pending",
    icon: Clock,
    card: "border-slate-200 bg-white",
    badge: "bg-slate-100 text-slate-600",
    step: "bg-slate-300 text-white",
  },
  running: {
    label: "In progress",
    icon: Loader2,
    card: "border-teal-500 bg-teal-50/70 motion-safe:animate-glow",
    badge: "bg-teal-600 text-white",
    step: "bg-teal-600 text-white",
  },
  completed: {
    label: "Completed",
    icon: Check,
    card: "border-teal-200 bg-white",
    badge: "bg-teal-50 text-teal-700",
    step: "bg-teal-600 text-white",
  },
  skipped: {
    label: "Skipped",
    icon: MinusCircle,
    card: "border-dashed border-slate-300 bg-slate-50 opacity-80",
    badge: "bg-slate-100 text-slate-500",
    step: "bg-slate-400 text-white",
  },
  waiting: {
    label: "Awaiting reviewer",
    icon: Clock,
    card: "border-amber-300 bg-amber-50/70",
    badge: "bg-amber-100 text-amber-800",
    step: "bg-amber-500 text-white",
  },
  failed: {
    label: "Failed",
    icon: XCircle,
    card: "border-red-300 bg-red-50/70",
    badge: "bg-red-100 text-red-700",
    step: "bg-red-500 text-white",
  },
};

function AgentNode({ agent, step }: { agent: AgentProgress; step: number }) {
  const style = STATUS_STYLE[agent.status];
  const Icon = style.icon;
  const running = agent.status === "running";

  return (
    <div className={`rounded-lg border p-3.5 transition-all duration-500 ${style.card}`}>
      <div className="flex items-start gap-3">
        <span className="relative flex size-7 shrink-0">
          {running && <span className="absolute inset-0 rounded-full bg-teal-500 opacity-60 motion-safe:animate-ping" aria-hidden />}
          <span
            className={`relative flex size-7 items-center justify-center rounded-full text-xs font-bold transition-colors duration-500 ${style.step}`}
          >
            {agent.status === "completed" ? (
              <Check key="done" className="size-4 motion-safe:animate-pop" aria-hidden />
            ) : (
              step
            )}
          </span>
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-navy">{agent.name}</p>
          <p className="mt-0.5 text-xs leading-snug text-slate-500">{agent.description}</p>
          {/* Re-keyed on status so the badge pops in whenever the status changes. */}
          <span
            key={agent.status}
            className={`mt-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold motion-safe:animate-pop ${style.badge}`}
          >
            <Icon className={`size-3 ${running ? "motion-safe:animate-spin" : ""}`} aria-hidden />
            {style.label}
          </span>
        </div>
      </div>
    </div>
  );
}

/** Vertical line into an agent: animated while that agent runs, teal once it is reached. */
function Connector({ target }: { target: AgentStatus | "reached" | "idle" }) {
  if (target === "running") {
    return (
      <div
        className="mx-auto h-5 w-0.5 bg-[repeating-linear-gradient(to_bottom,var(--color-teal-500)_0_6px,transparent_6px_12px)] motion-safe:animate-flow-down motion-reduce:bg-teal-500"
        aria-hidden
      />
    );
  }
  const reached = target === "reached" || (target !== "idle" && target !== "pending" && target !== "skipped");
  return (
    <div
      className={`mx-auto h-5 w-0.5 transition-colors duration-500 ${
        target === "skipped" ? "border-l-2 border-dashed border-slate-300 bg-transparent" : reached ? "bg-teal-500" : "bg-slate-300"
      }`}
      aria-hidden
    />
  );
}

function Bar({ reached }: { reached: boolean }) {
  return (
    <div
      className={`mx-auto h-0.5 w-1/2 transition-colors duration-500 ${reached ? "bg-teal-500" : "bg-slate-300"}`}
      aria-hidden
    />
  );
}

export function WorkflowChart({ claim }: { claim: ClaimProgress | null }) {
  const agents = claim?.agents ?? DEFAULT_AGENTS;
  const [ingestion, documents, policy, fraud, evaluation, approval] = agents;
  const status = claim ? WORKFLOW_STATUS_LABEL[claim.workflow_status] : null;

  const finished = agents.filter((agent) => FINISHED.includes(agent.status)).length;
  const percent = Math.round((finished / agents.length) * 100);
  const documentsDone = documents.status === "completed";
  const checksDone = policy.status === "completed" && fraud.status === "completed";

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6" aria-label="Claim processing workflow">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-navy">Agent workflow</h2>
          <p className="text-sm text-slate-500">
            {claim ? `Claim ${claim.claim_id.slice(0, 8).toUpperCase()}` : "Submit or select a claim to follow its progress."}
          </p>
        </div>
        {status && (
          <span key={claim?.workflow_status} className={`rounded-full px-2.5 py-1 text-xs font-semibold motion-safe:animate-pop ${status.tone}`}>
            {status.label}
          </span>
        )}
      </div>

      <div className="mt-4">
        <div className="flex justify-between text-xs text-slate-500">
          <span>
            {finished} of {agents.length} steps done
          </span>
          <span>{percent}%</span>
        </div>
        <div
          className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-100"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          aria-label="Workflow progress"
        >
          <div className="h-full rounded-full bg-teal-600 transition-[width] duration-700 ease-out" style={{ width: `${percent}%` }} />
        </div>
      </div>

      <ol className="mt-6" aria-live="polite">
        <li><AgentNode agent={ingestion} step={1} /></li>
        <li><Connector target={documents.status} /></li>
        <li><AgentNode agent={documents} step={2} /></li>
        <li>
          <Connector target={documentsDone ? "reached" : "idle"} />
          <Bar reached={documentsDone} />
          <div className="grid grid-cols-2">
            <Connector target={policy.status} />
            <Connector target={fraud.status} />
          </div>
        </li>
        <li className="grid grid-cols-2 gap-3">
          <AgentNode agent={policy} step={3} />
          <AgentNode agent={fraud} step={4} />
        </li>
        <li>
          <div className="grid grid-cols-2">
            <Connector target={policy.status === "completed" ? "reached" : "idle"} />
            <Connector target={fraud.status === "completed" ? "reached" : "idle"} />
          </div>
          <Bar reached={checksDone} />
        </li>
        <li>
          <Connector target={evaluation.status} />
        </li>
        <li><AgentNode agent={evaluation} step={5} /></li>
        <li><Connector target={approval.status} /></li>
        <li><AgentNode agent={approval} step={6} /></li>
      </ol>
    </section>
  );
}
