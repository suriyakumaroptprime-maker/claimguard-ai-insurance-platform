import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { AuthSplitLayout } from "@/components/auth/AuthSplitLayout";
import { LOGIN_ROLE_CONFIG, LOGIN_ROLES, isLoginRole } from "@/lib/login-roles";

export const dynamicParams = false;

export function generateStaticParams() {
  return LOGIN_ROLES.map((role) => ({ role }));
}

export async function generateMetadata({ params }: PageProps<"/login/[role]">): Promise<Metadata> {
  const { role } = await params;
  return isLoginRole(role) ? { title: LOGIN_ROLE_CONFIG[role].title } : {};
}

export default async function LoginPage({ params }: PageProps<"/login/[role]">) {
  const { role } = await params;
  if (!isLoginRole(role)) {
    notFound();
  }
  return <AuthSplitLayout role={role} config={LOGIN_ROLE_CONFIG[role]} />;
}
