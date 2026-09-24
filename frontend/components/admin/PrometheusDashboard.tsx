"use client";

import { getPrometheusDashboard } from "@/lib/api";
import { humanize } from "@/lib/format";

import {
  Bar,
  DashboardHeader,
  formatNumber,
  formatPercent,
  formatSeconds,
  latencyText,
  Notice,
  Panel,
  StatCard,
  Table,
  useDashboard,
} from "./ui";

const REFRESH_MS = 15_000;

export function PrometheusDashboard() {
  const { data, error, loading, refresh } = useDashboard(getPrometheusDashboard, REFRESH_MS);

  return (
    <div className="space-y-5">
      <DashboardHeader
        title="System & ML monitoring"
        subtitle="Prometheus metrics from the API · refreshes every 15 s"
        loading={loading}
        onRefresh={refresh}
      />
      {error && <Notice tone="error">{error}</Notice>}
      {!data && !error && <Notice tone="info">Loading metrics…</Notice>}
      {data && (
        <>
          <Notice tone="info">{data.source}. Collected {new Date(data.collected_at).toLocaleTimeString("en-IN")}.</Notice>

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Claims processed" value={formatNumber(data.workflow.processed)}
                      detail={`${data.workflow.completed} completed · ${data.workflow.stopped} stopped`} />
            <StatCard label="Workflow failures" value={formatNumber(data.workflow.failures)}
                      tone={data.workflow.failures ? "bad" : "good"} />
            <StatCard label="Workflow duration" value={formatSeconds(data.workflow.duration.avg)}
                      detail={`p95 ${formatSeconds(data.workflow.duration.p95)}`} />
            <StatCard label="HTTP requests" value={formatNumber(data.requests.total)}
                      detail={`${data.requests.errors_5xx} server errors (5xx)`}
                      tone={data.requests.errors_5xx ? "warn" : "default"} />
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <Panel title="Agents" note="Executions, failures and latency per agent">
              <Table
                headers={["Agent", "Runs", "Failures", "Success", "Latency"]}
                empty="No agent has run since the API started."
                rows={data.agents.map((agent) => [
                  humanize(agent.agent.replace(/^agent_\d_/, "")),
                  formatNumber(agent.executions),
                  <span key="f" className={agent.failures ? "text-red-700" : ""}>{formatNumber(agent.failures)}</span>,
                  formatPercent(agent.success_rate),
                  agent.latency.count ? latencyText(agent.latency) : "–",
                ])}
              />
            </Panel>

            <Panel title="ML model (Agent 4)" note="Operational metrics only: production predictions have no ground-truth labels.">
              {(() => {
                const clear = data.ml.predictions.CLEAR ?? 0;
                const flagged = data.ml.predictions.INVESTIGATION_REQUIRED ?? 0;
                const max = Math.max(clear, flagged, 1);
                return (
                  <div className="space-y-3">
                    <div>
                      <div className="flex justify-between"><span>CLEAR</span><span className="font-semibold">{clear}</span></div>
                      <Bar value={clear} max={max} tone="bg-emerald-500" />
                    </div>
                    <div>
                      <div className="flex justify-between"><span>INVESTIGATION_REQUIRED</span><span className="font-semibold">{flagged}</span></div>
                      <Bar value={flagged} max={max} tone="bg-amber-500" />
                    </div>
                    <dl className="grid grid-cols-2 gap-3 pt-2">
                      <div><dt className="text-slate-500">Investigation rate</dt><dd className="font-semibold">{formatPercent(data.ml.investigation_rate)}</dd></div>
                      <div><dt className="text-slate-500">Prediction latency</dt><dd className="font-semibold">{latencyText(data.ml.latency)}</dd></div>
                      <div><dt className="text-slate-500">Flagged without prediction</dt><dd className="font-semibold">{data.ml.flagged_without_prediction}</dd></div>
                      <div><dt className="text-slate-500">Model errors</dt><dd className="font-semibold">{Object.values(data.ml.errors).reduce((a, b) => a + b, 0)}</dd></div>
                    </dl>
                  </div>
                );
              })()}
            </Panel>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <Panel title="Offline model evaluation" note={data.ml.offline_evaluation.note}>
              {Object.keys(data.ml.offline_evaluation.metrics).length === 0 ? (
                <p className="text-slate-500">Not loaded (the model could not be read at API startup).</p>
              ) : (
                <>
                  <p className="mb-3 text-xs text-slate-500">
                    {data.ml.offline_evaluation.model} · {data.ml.offline_evaluation.dataset}
                  </p>
                  <div className="grid grid-cols-3 gap-3">
                    {Object.entries(data.ml.offline_evaluation.metrics).map(([metric, value]) => (
                      <div key={metric} className="rounded-md bg-slate-50 p-3">
                        <p className="text-xs text-slate-500 uppercase">{metric.replace("_", "-")}</p>
                        <p className="text-lg font-bold text-navy tabular-nums">{value.toFixed(3)}</p>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </Panel>

            <Panel title="API routes">
              <Table
                headers={["Route", "Requests", "Latency"]}
                empty="No requests recorded yet."
                rows={data.requests.routes.slice(0, 8).map((route) => [
                  <code key="r" className="text-xs">{route.route}</code>,
                  formatNumber(route.count),
                  latencyText(route.latency),
                ])}
              />
            </Panel>
          </div>

          <Panel title="Human decisions (Agent 6)">
            {Object.keys(data.human_decisions).length === 0 ? (
              <p className="text-slate-500">No decisions since the API started.</p>
            ) : (
              <div className="flex flex-wrap gap-3">
                {Object.entries(data.human_decisions).map(([decision, count]) => (
                  <span key={decision} className="rounded-full bg-slate-100 px-3 py-1 text-sm">
                    {humanize(decision)}: <strong>{count}</strong>
                  </span>
                ))}
              </div>
            )}
          </Panel>
        </>
      )}
    </div>
  );
}
