import { CheckCircle2, CircleDashed, FileText, Printer, ShieldCheck, Sparkles, XCircle } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import type { ClaimReportResponse, StepResult } from "@/lib/api";
import { formatCurrency, formatDateTime, humanize, WORKFLOW_STATUS_LABEL } from "@/lib/format";

const RESULT_STYLE: Record<StepResult, { label: string; icon: LucideIcon; tone: string }> = {
  SUCCESS: { label: "Success", icon: CheckCircle2, tone: "bg-emerald-50 text-emerald-700" },
  FAILURE: { label: "Failure", icon: XCircle, tone: "bg-red-50 text-red-700" },
  NOT_RUN: { label: "Not run", icon: CircleDashed, tone: "bg-slate-100 text-slate-500" },
};

const COVERAGE_LABEL = {
  COVERED: "Covered by your policy",
  NOT_COVERED: "Not covered by your policy",
  INSUFFICIENT_EVIDENCE: "Policy wording did not clearly cover this claim",
};

const ML_LABEL = {
  CLEAR: "Passed the ML screening",
  INVESTIGATION_REQUIRED: "Needs additional review by the claims team",
};

const DECISION_LABEL = {
  APPROVED: "Approved",
  REJECTED: "Rejected",
  REQUEST_MORE_INFORMATION: "More information requested",
};

function ResultBadge({ result }: { result: StepResult }) {
  const style = RESULT_STYLE[result];
  const Icon = style.icon;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${style.tone}`}>
      <Icon className="size-3.5" aria-hidden />
      {style.label}
    </span>
  );
}

function SummaryCard({ icon: Icon, title, value, detail }: { icon: LucideIcon; title: string; value: ReactNode; detail: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5">
      <div className="flex items-center gap-2 text-sm text-slate-500">
        <Icon className="size-4 text-teal-600" aria-hidden />
        {title}
      </div>
      <div className="mt-2">{value}</div>
      <p className="mt-2 text-xs text-slate-500">{detail}</p>
    </div>
  );
}

function Section({ title, result, children }: { title: string; result?: StepResult; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 break-inside-avoid">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-semibold text-navy">{title}</h3>
        {result && <ResultBadge result={result} />}
      </div>
      <div className="mt-4 text-sm">{children}</div>
    </section>
  );
}

function Row({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex justify-between gap-4 border-b border-slate-100 py-2 last:border-0">
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-right font-medium text-navy">{value}</dd>
    </div>
  );
}

export function ClaimReport({ data }: { data: ClaimReportResponse }) {
  const { report } = data;
  const documents = report.documents;
  const verifiedDocuments = documents.filter((doc) => doc.verified).length;
  const policy = report.policy_verification;
  const ml = report.ml_verification;
  const evaluation = report.claim_evaluation;
  const status = WORKFLOW_STATUS_LABEL[data.workflow_status];

  return (
    <section aria-labelledby="claim-report-title" className="motion-safe:animate-pop">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-bold tracking-wide text-teal-600 uppercase">All agents finished</p>
          <h2 id="claim-report-title" className="text-2xl font-bold tracking-tight text-navy">
            Claim report · {data.claim_id.slice(0, 8).toUpperCase()}
          </h2>
          <p className="text-sm text-slate-500">
            {data.policy_no} · submitted {formatDateTime(data.created_at)} ·{" "}
            <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${status.tone}`}>{status.label}</span>
          </p>
        </div>
        <button
          type="button"
          onClick={() => window.print()}
          className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-navy hover:border-teal-600 focus-visible:ring-2 focus-visible:ring-teal-600 focus-visible:outline-none print:hidden"
        >
          <Printer className="size-4" aria-hidden />
          Print / save as PDF
        </button>
      </div>

      <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          icon={Sparkles}
          title="Predicted claim amount"
          value={<p className="text-2xl font-bold text-navy">{formatCurrency(evaluation.predicted_payable_amount)}</p>}
          detail={`You claimed ${evaluation.claimed_amount ?? "an amount not found in the documents"}`}
        />
        <SummaryCard
          icon={FileText}
          title="Documents verified"
          value={<ResultBadge result={documents.length > 0 && verifiedDocuments === documents.length ? "SUCCESS" : documents.length ? "FAILURE" : "NOT_RUN"} />}
          detail={`${verifiedDocuments} of ${documents.length} documents read successfully`}
        />
        <SummaryCard
          icon={ShieldCheck}
          title="Policy verification"
          value={<ResultBadge result={policy.result} />}
          detail={policy.status ? COVERAGE_LABEL[policy.status] : "Not run"}
        />
        <SummaryCard
          icon={Sparkles}
          title="ML model verification"
          value={<ResultBadge result={ml.result} />}
          detail={ml.status ? ML_LABEL[ml.status] : "Not run"}
        />
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Section title="Claim evaluation" result={evaluation.result}>
          <dl>
            <Row label="Amount claimed" value={evaluation.claimed_amount ?? "Not found"} />
            <Row label="Estimated damage / bill amount" value={formatCurrency(evaluation.estimated_damage_amount)} />
            <Row label="Covered amount" value={formatCurrency(evaluation.covered_damage_amount)} />
            {(evaluation.deductions ?? []).map((deduction, index) => (
              <Row key={index} label={`Deduction: ${humanize(deduction.type)}`} value={`− ${formatCurrency(deduction.amount)}`} />
            ))}
            <Row label="Coverage limit" value={formatCurrency(evaluation.coverage_limit)} />
            <Row
              label="Predicted payable amount"
              value={<span className="text-base text-teal-700">{formatCurrency(evaluation.predicted_payable_amount)}</span>}
            />
          </dl>
          {evaluation.evaluation_status && evaluation.result === "FAILURE" && (
            <p className="mt-3 text-slate-500">Status: {humanize(evaluation.evaluation_status)}</p>
          )}
        </Section>

        <Section title="Policy verification" result={policy.result}>
          {policy.result === "NOT_RUN" ? (
            <p className="text-slate-500">This step did not run.</p>
          ) : (
            <>
              <dl>
                <Row label="Result" value={policy.status ? COVERAGE_LABEL[policy.status] : "-"} />
                <Row label="Coverage type" value={policy.coverage_type ?? "-"} />
                <Row label="Covered items" value={policy.covered_items?.join(", ") || "-"} />
                <Row label="Exclusions applied" value={policy.exclusions_triggered?.join(", ") || "None"} />
                <Row label="Coverage limit (policy)" value={policy.coverage_limit ?? "-"} />
              </dl>
              {policy.note && <p className="mt-3 text-slate-500">{policy.note}</p>}
              {policy.policy_evidence && policy.policy_evidence.length > 0 && (
                <div className="mt-4">
                  <p className="text-xs font-bold tracking-wide text-slate-500 uppercase">Policy wording used</p>
                  <ul className="mt-2 space-y-2">
                    {policy.policy_evidence.map((evidence, index) => (
                      <li key={index} className="rounded-md bg-slate-50 p-3">
                        <p className="font-semibold text-navy">{evidence.section}</p>
                        <p className="mt-1 text-xs whitespace-pre-line text-slate-600">{evidence.excerpt}…</p>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </Section>

        <Section title="Documents" result={documents.length ? (verifiedDocuments === documents.length ? "SUCCESS" : "FAILURE") : "NOT_RUN"}>
          <ul className="space-y-2">
            {documents.map((doc) => (
              <li key={doc.file_name} className="flex items-start justify-between gap-3 rounded-md bg-slate-50 p-3">
                <div className="min-w-0">
                  <p className="font-medium break-all text-navy">{doc.file_name}</p>
                  <p className="text-xs text-slate-500">
                    {humanize(doc.document_type)} · {doc.fields_extracted} fields read
                    {doc.read_method ? ` · ${doc.read_method === "pdf_text" ? "PDF text" : humanize(doc.read_method)}` : ""}
                  </p>
                  {doc.error && <p className="mt-1 text-xs text-red-700">{doc.error}</p>}
                </div>
                <ResultBadge result={doc.verified ? "SUCCESS" : "FAILURE"} />
              </li>
            ))}
            {documents.length === 0 && <li className="text-slate-500">No documents were processed.</li>}
          </ul>
        </Section>

        <Section title="ML model verification" result={ml.result}>
          {ml.result === "NOT_RUN" ? (
            <p className="text-slate-500">This step did not run.</p>
          ) : (
            <dl>
              <Row label="Result" value={ml.status ? ML_LABEL[ml.status] : "-"} />
              <Row label="Model" value={ml.model ?? "-"} />
              {ml.note && <Row label="Note" value={ml.note} />}
            </dl>
          )}
          <p className="mt-3 text-xs text-slate-500">
            The ML screening only decides whether a claim needs extra review. It never rejects a claim on its own.
          </p>
        </Section>
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Section title="Details read from your documents">
          <dl>
            {Object.entries(report.claim_details).map(([name, value]) => (
              <Row key={name} label={humanize(name)} value={<span className="font-normal">{value}</span>} />
            ))}
          </dl>
          {Object.keys(report.claim_details).length === 0 && <p className="text-slate-500">No details could be read.</p>}
        </Section>

        <Section title="Human review">
          {report.human_review.status === "PENDING" ? (
            <p className="text-slate-600">
              A claims reviewer will check this report and make the final decision. The predicted amount is a
              recommendation, not a final settlement.
            </p>
          ) : (
            <dl>
              <Row label="Decision" value={report.human_review.decision ? DECISION_LABEL[report.human_review.decision] : "-"} />
              <Row label="Approved amount" value={formatCurrency(report.human_review.approved_amount)} />
              {report.human_review.comments && <Row label="Comments" value={report.human_review.comments} />}
            </dl>
          )}
        </Section>
      </div>
    </section>
  );
}
