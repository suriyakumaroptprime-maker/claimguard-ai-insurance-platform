"use client";

import { useState } from "react";
import { Activity, FlaskConical, Workflow } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { LangSmithDashboard } from "./LangSmithDashboard";
import { PrometheusDashboard } from "./PrometheusDashboard";
import { RagasDashboard } from "./RagasDashboard";

type Tab = "prometheus" | "langsmith" | "ragas";

const TABS: { id: Tab; label: string; source: string; icon: LucideIcon }[] = [
  { id: "prometheus", label: "System & ML monitoring", source: "Prometheus", icon: Activity },
  { id: "langsmith", label: "Agent & LLM traces", source: "LangSmith", icon: Workflow },
  { id: "ragas", label: "RAG quality", source: "Ragas", icon: FlaskConical },
];

export function AdminDashboards({ fullName }: { fullName: string }) {
  const [tab, setTab] = useState<Tab>("prometheus");

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-bold tracking-wide text-teal-600 uppercase">Administrator</p>
        <h1 className="text-2xl font-bold tracking-tight text-navy sm:text-3xl">Observability & evaluation</h1>
        <p className="text-sm text-slate-500">Signed in as {fullName}. All data is served by the ClaimGuard API.</p>
      </div>

      <div role="tablist" aria-label="Dashboards" className="grid gap-2 sm:grid-cols-3">
        {TABS.map(({ id, label, source, icon: Icon }) => {
          const selected = tab === id;
          return (
            <button
              key={id}
              type="button"
              role="tab"
              id={`tab-${id}`}
              aria-selected={selected}
              aria-controls={`panel-${id}`}
              onClick={() => setTab(id)}
              className={`flex items-center gap-3 rounded-xl border p-4 text-left transition-colors focus-visible:ring-2 focus-visible:ring-teal-600 focus-visible:outline-none ${
                selected ? "border-teal-600 bg-teal-50" : "border-slate-200 bg-white hover:border-slate-300"
              }`}
            >
              <span className={`flex size-10 items-center justify-center rounded-lg ${selected ? "bg-teal-600 text-white" : "bg-slate-100 text-slate-600"}`}>
                <Icon className="size-5" aria-hidden />
              </span>
              <span>
                <span className="block font-semibold text-navy">{label}</span>
                <span className="text-xs text-slate-500">{source}</span>
              </span>
            </button>
          );
        })}
      </div>

      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === "prometheus" && <PrometheusDashboard />}
        {tab === "langsmith" && <LangSmithDashboard />}
        {tab === "ragas" && <RagasDashboard />}
      </div>
    </div>
  );
}
