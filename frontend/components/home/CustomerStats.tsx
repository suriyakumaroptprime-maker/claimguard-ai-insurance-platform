"use client";

import { useEffect, useState } from "react";
import { Users } from "lucide-react";

import type { Overview } from "@/lib/api";
import { INSURANCE_TYPE_DISPLAY } from "@/lib/insurance-types";

const COUNT_UP_MS = 1200;

/** Animates from 0 to target; jumps straight to it when reduced motion is preferred. */
function useCountUp(target: number): number {
  const [value, setValue] = useState(0);

  useEffect(() => {
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const progress = reduceMotion ? 1 : Math.min((now - start) / COUNT_UP_MS, 1);
      setValue(Math.round(target * (1 - (1 - progress) ** 3))); // ease-out
      if (progress < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target]);

  return value;
}

export function CustomerStats({ overview }: { overview: Overview }) {
  const total = useCountUp(overview.total_customers);
  const largest = Math.max(1, ...overview.insurance_types.map((type) => type.customer_count));

  return (
    <section className="flex h-full flex-col rounded-2xl bg-navy p-6 text-white" aria-label="Customer statistics">
      <span className="flex size-11 items-center justify-center rounded-xl bg-brand/15 text-brand">
        <Users className="size-5" aria-hidden />
      </span>
      <p className="mt-5 text-sm text-slate-300">Total customers</p>
      <p className="text-6xl font-bold tracking-tight tabular-nums" aria-live="polite">
        {total.toLocaleString("en-IN")}
      </p>
      <p className="mt-1 text-sm text-slate-400">across {overview.insurance_types.length} insurance types</p>

      <ul className="mt-8 space-y-4">
        {INSURANCE_TYPE_DISPLAY.map((display) => {
          const type = overview.insurance_types.find((item) => item.code === display.code);
          if (!type) return null;
          const Icon = display.icon;
          return (
            <li key={display.code}>
              <div className="flex items-center justify-between text-sm">
                <span className="flex items-center gap-2 text-slate-200">
                  <Icon className="size-4 text-brand" aria-hidden />
                  {type.name}
                </span>
                <span className="font-semibold tabular-nums">{type.customer_count}</span>
              </div>
              <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-white/10">
                <div
                  className="h-full rounded-full bg-brand transition-[width] duration-1000 ease-out"
                  style={{ width: `${(type.customer_count / largest) * 100}%` }}
                />
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
