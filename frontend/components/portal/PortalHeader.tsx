import { LogOut } from "lucide-react";

import { Logo } from "@/components/brand/Logo";

export function PortalHeader({ onSignOut }: { onSignOut?: () => void }) {
  return (
    <header className="flex items-center justify-between bg-navy px-6 py-5 sm:px-12">
      <Logo />
      {onSignOut && (
        <button
          type="button"
          onClick={onSignOut}
          className="inline-flex items-center gap-2 rounded-md px-3 py-2 text-sm font-semibold text-white hover:bg-white/10 focus-visible:ring-2 focus-visible:ring-brand focus-visible:outline-none"
        >
          <LogOut className="size-4" aria-hidden />
          Sign out
        </button>
      )}
    </header>
  );
}
