import { Mail, MapPin, Phone, UserRound } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import type { Customer } from "@/lib/api";

function Detail({ icon: Icon, label, value }: { icon: LucideIcon; label: string; value: string }) {
  return (
    <div className="flex items-start gap-3">
      <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-sky-100 text-teal-600">
        <Icon className="size-4" aria-hidden />
      </span>
      <div className="min-w-0">
        <dt className="text-xs text-slate-500">{label}</dt>
        <dd className="mt-0.5 text-sm font-medium break-words text-navy">{value}</dd>
      </div>
    </div>
  );
}

export function CustomerDetails({ customer }: { customer: Customer }) {
  const location = [customer.city, customer.state].filter(Boolean).join(", ") || "Not provided";

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6">
      <p className="text-xs font-bold tracking-wide text-teal-600 uppercase">Customer details</p>
      <h1 className="mt-1 text-2xl font-bold tracking-tight text-navy sm:text-3xl">{customer.full_name}</h1>
      <dl className="mt-6 grid gap-5 sm:grid-cols-2">
        <Detail icon={UserRound} label="Customer ID" value={customer.customer_id} />
        <Detail icon={Mail} label="Email" value={customer.email} />
        <Detail icon={Phone} label="Phone" value={customer.phone ?? "Not provided"} />
        <Detail icon={MapPin} label="Location" value={location} />
      </dl>
    </section>
  );
}
