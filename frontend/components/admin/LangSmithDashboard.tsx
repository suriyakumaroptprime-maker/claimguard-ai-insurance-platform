"use client";

import { ExternalLink } from "lucide-react";

import { getLangSmithDashboard } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";

import {
  Bar,
  DashboardHeader,
  formatNumber,
  formatSeconds,
  latencyText,
  Notice,
  Panel,
  StatCard,
  Table,
  useDashboard,
} from "./ui";

export function LangSmithDashboard() {
  const { data, error, loading, refresh } = useDashboard(getLangSmithDashboard);
  const maxAgentRuns = Math.max(1, ...(data?.agents ?? []).map((agent) => agent.runs));

  return (
    <div className="space-y-5">
      <DashboardHeader
        title="Agent & LLM traces"
        subtitle={`LangSmith project ${data?.project ?? ""} · last ${data?.window_days ?? 7} days · cached for 2 minutes`}
        loading={loading}
        onRefresh={refresh}
      >
        {data?.project_url && (
          <a
            href={data.project_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-2 rounded-md bg-navy px-3 py-2 text-sm font-semibold text-white hover:bg-navy-hover"
          >
            Open in LangSmith
            <ExternalLink className="size-4" aria-hidden />
          </a>
        )}
      </DashboardHeader>

      {error && <Notice tone="error">{error}</Notice>}
      {!data && !error && <Notice tone="info">Loading traces from LangSmith…</Notice>}
      {data && !data.enabled && <Notice tone="warn">{data.reason}</Notice>}
      {data?.error && <Notice tone="error">{data.error}</Notice>}
      {data?.stale && <Notice tone="warn">Showing the last data received. {data.warning}</Notice>}

      {data?.claims && data.agents && data.llm && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Claim traces" value={formatNumber(data.claims.traces)}
                      detail={`${data.claims.errors} with errors`} tone={data.claims.errors ? "warn" : "default"} />
            <StatCard label="Trace latency" value={formatSeconds(data.claims.latency.avg)}
                      detail={`p95 ${formatSeconds(data.claims.latency.p95)}`} />
            <StatCard label="LLM calls" value={formatNumber(data.llm.calls)}
                      detail={`${data.llm.errors} errors · ${latencyText(data.llm.latency)}`}
                      tone={data.llm.errors ? "warn" : "default"} />
            <StatCard label="Tokens" value={formatNumber(data.llm.tokens.total)}
                      detail={`${formatNumber(data.llm.tokens.input)} in · ${formatNumber(data.llm.tokens.output)} out`} />
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <Panel title="Agent runs" note="Runs, errors and latency per agent, from LangSmith traces">
              <ul className="space-y-3">
                {data.agents.map((agent) => (
                  <li key={agent.agent}>
                    <div className="flex justify-between gap-3">
                      <span>{humanize(agent.agent.replace(/^agent_\d_/, ""))}</span>
                      <span className="text-xs text-slate-500">
                        {agent.runs} runs · {agent.errors} errors · {latencyText(agent.latency)}
                      </span>
                    </div>
                    <Bar value={agent.runs} max={maxAgentRuns} tone={agent.errors ? "bg-amber-500" : "bg-teal-600"} />
                  </li>
                ))}
              </ul>
            </Panel>

            <Panel title="Models">
              <Table
                headers={["Model", "Calls"]}
                empty="No LLM calls in this period."
                rows={Object.entries(data.llm.models).map(([model, calls]) => [<code key="m" className="text-xs">{model}</code>, calls])}
              />
            </Panel>
          </div>

          <Panel title="Recent claim traces" note="Ragas scores appear here after running the evaluation with --push-langsmith.">
            <Table
              headers={["Claim", "Started", "Duration", "Workflow status", "Ragas"]}
              empty="No claim traces in this period."
              rows={data.claims.recent.map((claim) => [
                <code key="c" className="text-xs">{claim.claim_id.slice(0, 8).toUpperCase()}</code>,
                claim.started_at ? formatDateTime(claim.started_at) : "–",
                formatSeconds(claim.latency_s),
                claim.status === "error" ? (
                  <span key="s" className="text-red-700">Error</span>
                ) : (
                  humanize(claim.workflow_status ?? "unknown")
                ),
                Object.keys(claim.ragas).length
                  ? Object.entries(claim.ragas).map(([key, value]) => `${key.replace("ragas_", "")} ${value.toFixed(2)}`).join(" · ")
                  : "–",
              ])}
            />
          </Panel>
        </>
      )}
    </div>
  );
}
