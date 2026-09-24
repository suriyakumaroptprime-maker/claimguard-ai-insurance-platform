"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Upload, X } from "lucide-react";

import { Button } from "@/components/ui/Button";
import { ApiError, submitClaim, type Policy } from "@/lib/api";

// Same limits the backend enforces.
const ACCEPTED_TYPES = ".pdf,.png,.jpg,.jpeg";
const MAX_FILES = 10;
const MAX_FILE_BYTES = 10 * 1024 * 1024;

interface NewClaimDialogProps {
  open: boolean;
  policies: Policy[];
  onClose: () => void;
  onSubmitted: (claimId: string, policyNo: string) => void;
}

function validateFiles(files: File[]): string {
  if (files.length === 0) return "Choose at least one document.";
  if (files.length > MAX_FILES) return `Choose at most ${MAX_FILES} documents.`;
  const tooLarge = files.find((file) => file.size > MAX_FILE_BYTES);
  return tooLarge ? `${tooLarge.name} is larger than 10 MB.` : "";
}

export function NewClaimDialog({ open, policies, onClose, onSubmitted }: NewClaimDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (open && !dialog?.open) dialog?.showModal();
    if (!open && dialog?.open) dialog.close();
  }, [open]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const files = form.getAll("files").filter((item): item is File => item instanceof File && item.size > 0);

    const fileError = validateFiles(files);
    if (fileError) {
      setError(fileError);
      return;
    }

    setError("");
    setSubmitting(true);
    try {
      const policyNo = String(form.get("policy_no"));
      const { claim_id } = await submitClaim(policyNo, files);
      event.currentTarget?.reset();
      onSubmitted(claim_id, policyNo);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      aria-labelledby="new-claim-title"
      className="m-auto w-[calc(100%-2rem)] max-w-lg rounded-xl bg-white p-0 shadow-xl backdrop:bg-navy/60"
    >
      <form onSubmit={handleSubmit} className="p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="new-claim-title" className="text-xl font-bold text-navy">
              Add a claim
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              Upload your claim documents. Our agents will process them and a reviewer will make the final
              decision.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded-md p-1 text-slate-500 hover:text-navy focus-visible:ring-2 focus-visible:ring-teal-600 focus-visible:outline-none"
          >
            <X className="size-5" aria-hidden />
          </button>
        </div>

        <label htmlFor="claim-policy" className="mt-6 block text-xs font-bold tracking-wide text-navy uppercase">
          Policy
        </label>
        <select
          id="claim-policy"
          name="policy_no"
          required
          className="mt-2 h-[50px] w-full rounded-lg border border-slate-200 bg-slate-100 px-4 text-[15px] text-navy focus:border-teal-600 focus:bg-white focus:ring-3 focus:ring-teal-600/15 focus:outline-none"
        >
          {policies.map((policy) => (
            <option key={policy.policy_no} value={policy.policy_no}>
              {policy.policy_name} ({policy.policy_no})
            </option>
          ))}
        </select>

        <label htmlFor="claim-files" className="mt-5 block text-xs font-bold tracking-wide text-navy uppercase">
          Documents
        </label>
        <div className="mt-2 rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4">
          <div className="flex items-center gap-2 text-sm text-slate-600">
            <Upload className="size-4 text-teal-600" aria-hidden />
            PDF, PNG or JPG · up to {MAX_FILES} files · 10 MB each
          </div>
          <input
            id="claim-files"
            name="files"
            type="file"
            multiple
            required
            accept={ACCEPTED_TYPES}
            className="mt-3 block w-full text-sm text-slate-600 file:mr-3 file:rounded-md file:border-0 file:bg-navy file:px-3 file:py-2 file:text-sm file:font-semibold file:text-white hover:file:bg-navy-hover"
          />
        </div>

        <p role="alert" className="mt-4 rounded-md bg-red-50 px-4 py-2.5 text-sm text-red-700 empty:hidden">
          {error}
        </p>

        <div className="mt-6">
          <Button type="submit" disabled={submitting}>
            {submitting ? "Submitting…" : "Submit claim"}
          </Button>
        </div>
      </form>
    </dialog>
  );
}
