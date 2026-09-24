export const LOGIN_ROLES = ["policyholder", "admin", "executive"] as const;

export type LoginRole = (typeof LOGIN_ROLES)[number];

export interface LoginRoleConfig {
  title: string;
  subtitle: string;
  identifier: {
    label: string;
    placeholder: string;
    type: "email" | "text";
    autoComplete: string;
  };
  passwordHelp: { label: string; href: string };
  panel: {
    side: "left" | "right";
    image: string;
    imageAlt: string;
    badge: string;
    title: string;
    description: string;
  };
}

// Destinations for the helper links are not defined yet, so they point to "#".
export const LOGIN_ROLE_CONFIG: Record<LoginRole, LoginRoleConfig> = {
  policyholder: {
    title: "Policyholder Login",
    subtitle:
      "Verify your identity to report claims, track fast settlements, or change premium settings.",
    identifier: {
      label: "Policyholder Email Address",
      placeholder: "e.g. policyholder@claimguard.ai",
      type: "email",
      autoComplete: "email",
    },
    passwordHelp: { label: "Forgot Registered Email?", href: "#" },
    panel: {
      side: "left",
      image: "/images/login/policyholder.webp",
      imageAlt: "Car inside a modern inspection garage",
      badge: "Policyholder Secure Node",
      title: "Micro-Instant Settlements",
      description:
        "ClaimGuard's smart visual telemetry evaluates damaged assets instantly, triggering bank payouts directly to policyholder accounts.",
    },
  },
  admin: {
    title: "Administrator Login",
    subtitle:
      "Authenticate to oversee cognitive models, configure platform APIs, and analyze risk filters.",
    identifier: {
      label: "Admin Security Credentials ID",
      placeholder: "e.g. AD-904-CLAIMGUARD",
      type: "text",
      autoComplete: "username",
    },
    passwordHelp: { label: "Verify Hardware Security Key", href: "#" },
    panel: {
      side: "left",
      image: "/images/login/admin.webp",
      imageAlt: "Data center corridor with server racks",
      badge: "Administrator Secure Node",
      title: "Platform Model Management",
      description:
        "Administrators configure the threshold gates for auto-settlement, review risk models, and audit compliance indices.",
    },
  },
  executive: {
    title: "Operations Executive Login",
    subtitle:
      "Log in to review aggregate risk indicators, macro performance graphs, and overall system telemetry.",
    identifier: {
      label: "Executive Analytics ID",
      placeholder: "e.g. EM-119-STRATEGY",
      type: "text",
      autoComplete: "username",
    },
    passwordHelp: { label: "Recover Executive Passcode", href: "#" },
    panel: {
      side: "right",
      image: "/images/login/executive.webp",
      imageAlt: "Analytics dashboard with financial charts",
      badge: "Operations Executive Secure Node",
      title: "Aggregated Loss Analytics",
      description:
        "Operations Executives command real-time macro telemetry, inspecting risk variance across the four global categories.",
    },
  },
};

export function isLoginRole(value: string): value is LoginRole {
  return (LOGIN_ROLES as readonly string[]).includes(value);
}
