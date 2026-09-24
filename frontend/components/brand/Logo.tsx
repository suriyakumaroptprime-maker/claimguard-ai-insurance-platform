import { ShieldCheck } from "lucide-react";

export function Logo() {
  return (
    <div className="flex items-center gap-3">
      <span className="flex size-10 items-center justify-center rounded-lg bg-brand">
        <ShieldCheck className="size-5 text-navy" strokeWidth={2.25} aria-hidden />
      </span>
      <span className="text-2xl text-white">
        ClaimGuard <span className="text-brand-text">AI</span>
      </span>
    </div>
  );
}
