"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import { RefreshCw } from "lucide-react";

import { ApiError, type LatencySummary } from "@/lib/api";

export function formatSeconds(value: number | null | undefined): string {
  if (value === null || value === undefined) return "–";
  return value < 1 ? `${Math.round(value * 1000)} ms` : `${value.toFixed(2)} s`;
}

export function formatPercent(value: number | null | undefined): string {
  return value === null || value === undefined ? "–" : `${(value * 100).toFixed(1)}%`;
}

export function formatNumber(value: number | null | undefined): string {
  return value === null || value === undefined ? "–" : value.toLocaleString("en-IN");
}

export function latencyText(latency: LatencySummary): string {
  return `${formatSeconds(latency.avg)} avg · ${formatSeconds(latency.p95)} p95`;
}

/** Load a dashboard endpoint, optionally refreshing on an interval. */
export function useDashboard<T>(load: () => Promise<T>, refreshMs?: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(() => {
    setLoading(true);
    load()
      .then((result) => {
        setData(result);
        setError("");
      })
      .catch((caught) => setError(caught instanceof ApiError ? caught.message : "Could not load the dashboard."))
      .finally(() => setLoading(false));
  }, [load]);

  useEffect(() => {
    let timer: ReturnType<typeof setInterval> | undefined;
    const initial = setTimeout(refresh, 0);
    if (refreshMs) timer = setInterval(refresh, refreshMs);
    return () => {
      clearTimeout(initial);
      if (timer) clearInterval(timer);
    };
  }, [refresh, refreshMs]);

  return { data, error, loading, refresh };
}

export function DashboardHeader({ title, subtitle, loading, onRefresh, children }: {
  title: string;
  subtitle: string;
  loading: boolean;
  onRefresh: () => void;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 className="text-xl font-bold text-navy">{title}</h2>
        <p className="text-sm text-slate-500">{subtitle}</p>
      </div>
      <div className="flex items-center gap-2">
        {children}
        <button
          type="button"
          onClick={onRefresh}
          className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-navy hover:border-teal-600 focus-visible:ring-2 focus-visible:ring-teal-600 focus-visible:outline-none"
        >
          <RefreshCw className={`size-4 ${loading ? "motion-safe:animate-spin" : ""}`} aria-hidden />
          Refresh
        </button>
      </div>
    </div>
  );
}

export function StatCard({ label, value, detail, tone = "default" }: {
  label: string;
  value: ReactNode;
  detail?: string;
  tone?: "default" | "good" | "warn" | "bad";
}) {
  const toneClass = { default: "text-navy", good: "text-emerald-700", warn: "text-amber-700", bad: "text-red-700" }[tone];
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5">
      <p className="text-sm text-slate-500">{label}</p>
      <p className={`mt-1 text-2xl font-bold tabular-nums ${toneClass}`}>{value}</p>
      {detail && <p className="mt-1 text-xs text-slate-500">{detail}</p>}
    </div>
  );
}

export function Panel({ title, children, note }: { title: string; children: ReactNode; note?: string }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6">
      <h3 className="text-base font-semibold text-navy">{title}</h3>
      {note && <p className="mt-1 text-xs text-slate-500">{note}</p>}
      <div className="mt-4 text-sm">{children}</div>
    </section>
  );
}

export function Bar({ value, max, tone = "bg-teal-600" }: { value: number; max: number; tone?: string }) {
  const width = max > 0 ? Math.max(2, (value / max) * 100) : 0;
  return (
    <div className="h-2 overflow-hidden rounded-full bg-slate-100">
      <div className={`h-full rounded-full transition-[width] duration-700 ${tone}`} style={{ width: `${width}%` }} />
    </div>
  );
}

export function Table({ headers, rows, empty }: { headers: string[]; rows: ReactNode[][]; empty: string }) {
  if (rows.length === 0) return <p className="text-slate-500">{empty}</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-xs text-slate-500 uppercase">
            {headers.map((header) => (
              <th key={header} className="py-2 pr-4 font-semibold">{header}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((cells, index) => (
            <tr key={index} className="border-b border-slate-100 last:border-0">
              {cells.map((cell, cellIndex) => (
                <td key={cellIndex} className="py-2 pr-4 text-navy">{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Notice({ tone, children }: { tone: "info" | "warn" | "error"; children: ReactNode }) {
  const toneClass = {
    info: "bg-slate-50 text-slate-600",
    warn: "bg-amber-50 text-amber-800",
    error: "bg-red-50 text-red-700",
  }[tone];
  return <p role={tone === "error" ? "alert" : undefined} className={`rounded-md px-4 py-3 text-sm ${toneClass}`}>{children}</p>;
}
