import type { InputHTMLAttributes, ReactNode } from "react";
import type { LucideIcon } from "lucide-react";

interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  id: string;
  label: string;
  icon: LucideIcon;
  labelAction?: ReactNode;
  trailing?: ReactNode;
}

export function TextField({
  id,
  label,
  icon: Icon,
  labelAction,
  trailing,
  className = "",
  ...inputProps
}: TextFieldProps) {
  return (
    <div>
      <div className="flex items-center justify-between gap-4">
        <label htmlFor={id} className="text-xs font-bold tracking-wide text-navy uppercase">
          {label}
        </label>
        {labelAction}
      </div>
      <div className="relative mt-2">
        <Icon
          className="pointer-events-none absolute top-1/2 left-4 size-[18px] -translate-y-1/2 text-slate-500"
          aria-hidden
        />
        <input
          id={id}
          className={`h-[50px] w-full rounded-lg border border-slate-200 bg-slate-100 pr-12 pl-11 text-[15px] text-navy transition-colors placeholder:text-slate-500 focus:border-teal-600 focus:bg-white focus:ring-3 focus:ring-teal-600/15 focus:outline-none ${className}`}
          {...inputProps}
        />
        {trailing && <div className="absolute top-1/2 right-3 -translate-y-1/2">{trailing}</div>}
      </div>
    </div>
  );
}
