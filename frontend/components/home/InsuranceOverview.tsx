"use client";

import { useEffect, useState } from "react";

import { CustomerStats } from "@/components/home/CustomerStats";
import { InsuranceTile } from "@/components/home/InsuranceTile";
import { ApiError, getOverview, type Overview } from "@/lib/api";
import { INSURANCE_TYPE_DISPLAY } from "@/lib/insurance-types";

export function InsuranceOverview() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getOverview()
      .then(setOverview)
      .catch((caught) => setError(caught instanceof ApiError ? caught.message : "Could not load statistics."));
  }, []);

  return (
    <section aria-labelledby="insurance-heading" className="mt-14">
      <h2 id="insurance-heading" className="text-2xl font-bold tracking-tight text-navy">
        Insurance we offer
      </h2>
      <p className="mt-1 text-slate-500">Every claim is processed by our six-agent AI workflow and approved by a person.</p>

      <div className="mt-6 grid gap-5 lg:grid-cols-12">
        <div className="grid gap-5 sm:grid-cols-2 lg:col-span-8">
          {INSURANCE_TYPE_DISPLAY.map((display) => (
            <InsuranceTile
              key={display.code}
              display={display}
              summary={overview?.insurance_types.find((type) => type.code === display.code)}
            />
          ))}
        </div>

        <div className="lg:col-span-4">
          {overview && <CustomerStats overview={overview} />}
          {!overview && !error && (
            <div className="h-full min-h-[300px] animate-pulse rounded-2xl bg-navy/90" aria-label="Loading statistics" />
          )}
          {error && (
            <p role="alert" className="rounded-2xl bg-red-50 p-6 text-sm text-red-700">
              {error}
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
