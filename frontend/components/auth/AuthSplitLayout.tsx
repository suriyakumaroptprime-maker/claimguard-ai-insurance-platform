import { BrandPanel } from "@/components/auth/BrandPanel";
import { LoginFormSection } from "@/components/auth/LoginFormSection";
import { Logo } from "@/components/brand/Logo";
import type { LoginRole, LoginRoleConfig } from "@/lib/login-roles";

export function AuthSplitLayout({ role, config }: { role: LoginRole; config: LoginRoleConfig }) {
  const panelOnRight = config.panel.side === "right";

  return (
    <main className={`flex min-h-screen flex-col lg:flex-row ${panelOnRight ? "lg:flex-row-reverse" : ""}`}>
      {/* Below lg the brand panel collapses into a compact header. */}
      <header className="bg-navy px-6 py-5 sm:px-10 lg:hidden">
        <Logo />
      </header>
      <BrandPanel panel={config.panel} />
      <LoginFormSection role={role} config={config} />
    </main>
  );
}
