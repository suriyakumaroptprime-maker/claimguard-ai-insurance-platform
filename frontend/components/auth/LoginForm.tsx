"use client";

import { useId, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { User } from "lucide-react";

import { Button } from "@/components/ui/Button";
import { PasswordField } from "@/components/ui/PasswordField";
import { TextField } from "@/components/ui/TextField";
import { ApiError, login } from "@/lib/api";
import type { LoginRole, LoginRoleConfig } from "@/lib/login-roles";

interface LoginFormProps {
  role: LoginRole;
  identifier: LoginRoleConfig["identifier"];
  passwordHelp: LoginRoleConfig["passwordHelp"];
}

export function LoginForm({ role, identifier, passwordHelp }: LoginFormProps) {
  const id = useId();
  const router = useRouter();
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError("");
    setSubmitting(true);
    try {
      await login(role, String(form.get("identifier")), String(form.get("password")));
      router.push("/portal");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="mt-9 space-y-5">
      <TextField
        id={`${id}-identifier`}
        name="identifier"
        label={identifier.label}
        icon={User}
        type={identifier.type}
        placeholder={identifier.placeholder}
        autoComplete={identifier.autoComplete}
        required
      />
      <PasswordField
        id={`${id}-password`}
        name="password"
        label="Secured Password"
        placeholder="••••••••••••••••"
        autoComplete="current-password"
        required
        labelAction={
          <a
            href={passwordHelp.href}
            className="text-xs font-semibold text-teal-600 hover:text-teal-700 focus-visible:underline focus-visible:outline-none"
          >
            {passwordHelp.label}
          </a>
        }
      />

      <p role="alert" className="rounded-md bg-red-50 px-4 py-2.5 text-sm text-red-700 empty:hidden">
        {error}
      </p>

      <div className="pt-3">
        <Button type="submit" disabled={submitting}>
          {submitting ? "Authenticating…" : "Authenticate & Initialize Session"}
        </Button>
      </div>
    </form>
  );
}
