import type { ButtonHTMLAttributes } from "react";

export function Button({ className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      className={`h-[50px] w-full rounded-md bg-navy text-base font-semibold text-white transition-colors hover:bg-navy-hover focus-visible:ring-3 focus-visible:ring-teal-600/40 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60 ${className}`}
      {...props}
    />
  );
}
