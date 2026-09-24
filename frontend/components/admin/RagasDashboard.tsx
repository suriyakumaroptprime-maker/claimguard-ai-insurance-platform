"use client";

import { getRagasDashboard, type RagasMetricResult } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";

import { DashboardHeader, Notice, Panel, StatCard, Table, useDashboard } from "./ui";

const METRIC_HELP: Record<string, string> = {
  faithfulness: "Is Agent 3's answer supported by the retrieved policy text?",
  answer_relevancy: "Does the answer address the claim?",
  context_precision: "Are the relevant policy chunks ranked first?",
  context_recall: "Does the context contain what the reference answer needs? (needs reference answers)",
};

function scoreTone(value: number | null): "good" | "warn" | "bad" | "default" {
  if (value === null) return "default";
  return value >= 0.75 ? "good" : value >= 0.5 ? "warn" : "bad";
}

function cell(result: RagasMetricResult) {
  if (result.score !== undefined) return result.score.toFixed(2);
  if (result.skipped) return <span className="text-slate-400">skipped</span>;
  return <span className="text-red-700" title={result.error}>error</span>;
}

export function RagasDashboard() {
  const { data, error, loading, refresh } = useDashboard(getRagasDashboard);
  const metrics = Object.keys(METRIC_HELP);

  return (
    <div className="space-y-5">
      <DashboardHeader
        title="RAG quality (Agent 3)"
        subtitle="Ragas evaluation of policy verification · run offline, never during a claim"
        loading={loading}
        onRefresh={refresh}
      />
      {error && <Notice tone="error">{error}</Notice>}
      {!data && !error && <Notice tone="info">Loading evaluation results…</Notice>}
      {data && !data.available && (
        <Notice tone="warn">
          No Ragas evaluation has been run yet. Run: <code className="text-xs">{data.how_to_run}</code>
        </Notice>
      )}

      {data?.latest && (
        <>
          <Notice tone="info">
            Latest evaluation {formatDateTime(data.latest.evaluated_at)} on {data.latest.samples} claims. To re-run:{" "}
            <code className="text-xs">{data.how_to_run}</code>
          </Notice>

          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {metrics.map((metric) => {
              const summary = data.latest!.summary[metric];
              const detail = summary.mean === null && summary.skipped
                ? `Skipped for ${summary.skipped} claims: no reference answers`
                : `${summary.scored} scored${summary.errors ? ` · ${summary.errors} errors` : ""}`;
              return (
                <StatCard
                  key={metric}
                  label={humanize(metric)}
                  value={summary.mean === null ? "–" : summary.mean.toFixed(2)}
                  detail={detail}
                  tone={scoreTone(summary.mean)}
                />
              );
            })}
          </div>

          <Panel title="What the metrics mean">
            <dl className="grid gap-3 sm:grid-cols-2">
              {metrics.map((metric) => (
                <div key={metric}>
                  <dt className="font-semibold text-navy">{humanize(metric)}</dt>
                  <dd className="text-slate-600">{METRIC_HELP[metric]}</dd>
                </div>
              ))}
            </dl>
          </Panel>

          <Panel title="Per claim">
            <Table
              headers={["Claim", "Policy", "Reference", ...metrics.map(humanize)]}
              empty="No samples."
              rows={data.latest.results.map((row) => [
                <code key="c" className="text-xs">{(row.claim_id ?? row.sample_id).slice(0, 8).toUpperCase()}</code>,
                row.policy_no ?? "–",
                row.has_reference ? "Yes" : "No",
                ...metrics.map((metric) => cell(row.metrics[metric])),
              ])}
            />
          </Panel>

          {data.history && data.history.length > 1 && (
            <Panel title="Evaluation history">
              <Table
                headers={["Evaluated", "Claims", ...metrics.map(humanize)]}
                empty="No history."
                rows={data.history.map((run) => [
                  formatDateTime(run.evaluated_at),
                  run.samples,
                  ...metrics.map((metric) => (run.means[metric] === null ? "–" : run.means[metric]!.toFixed(2))),
                ])}
              />
            </Panel>
          )}
        </>
      )}
    </div>
  );
}
