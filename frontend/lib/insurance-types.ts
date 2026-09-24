import { Car, HeartPulse, Home, Plane } from "lucide-react";
import type { LucideIcon } from "lucide-react";

export interface InsuranceTypeDisplay {
  code: string;
  icon: LucideIcon;
  gradient: string; // Tailwind gradient classes for the illustrated tile
  image?: string; // optional photo in /public; overrides the illustration when set
}

// Display order on the website. Names, descriptions and counts come from the API.
export const INSURANCE_TYPE_DISPLAY: InsuranceTypeDisplay[] = [
  { code: "MOTOR", icon: Car, gradient: "from-navy via-slate-700 to-teal-500" },
  { code: "HEALTH", icon: HeartPulse, gradient: "from-navy via-teal-800 to-emerald-500" },
  { code: "HOME", icon: Home, gradient: "from-navy via-indigo-800 to-sky-500" },
  { code: "TRAVEL", icon: Plane, gradient: "from-navy via-cyan-800 to-cyan-400" },
];
