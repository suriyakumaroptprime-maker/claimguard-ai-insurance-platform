import type { LoginRole } from "@/lib/login-roles";

// Set at build time (frontend/.env.local, or the Docker build argument).
const API_URL = process.env.NEXT_PUBLIC_API_URL;

export interface CurrentUser {
  username: string;
  role: LoginRole;
  full_name: string;
  customer_id: string | null;
}

export interface Customer {
  customer_id: string;
  full_name: string;
  email: string;
  phone: string | null;
  city: string | null;
  state: string | null;
}

export interface Policy {
  policy_no: string;
  policy_name: string;
  insurance_type_code: string;
  sum_insured: string;
  premium: string;
  coverage_summary: string | null;
  policy_status: string;
  policy_start_date: string;
  policy_end_date: string;
}

export interface Profile {
  customer: Customer;
  policies: Policy[];
}

export type WorkflowStatus =
  | "RUNNING"
  | "INGESTION_FAILED"
  | "AWAITING_HUMAN_REVIEW"
  | "MORE_INFORMATION_REQUESTED"
  | "COMPLETED"
  | "ERROR";

export interface ClaimSummary {
  claim_id: string;
  policy_no: string;
  workflow_status: WorkflowStatus;
  created_at: string;
  updated_at: string;
}

export type AgentStatus = "pending" | "running" | "completed" | "skipped" | "waiting" | "failed";

export interface AgentProgress {
  key: string;
  name: string;
  description: string;
  status: AgentStatus;
}

export interface ClaimProgress extends ClaimSummary {
  agents: AgentProgress[];
}

export interface InsuranceTypeSummary {
  code: string;
  name: string;
  description: string | null;
  policy_count: number;
  customer_count: number;
}

export interface Overview {
  total_customers: number;
  insurance_types: InsuranceTypeSummary[];
}

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!API_URL) {
    throw new ApiError("The API address is not configured (NEXT_PUBLIC_API_URL).", 0);
  }
  // JSON bodies need a content type; FormData sets its own multipart boundary.
  const headers = typeof init.body === "string" ? { "Content-Type": "application/json" } : undefined;
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers,
      credentials: "include", // send and receive the session cookie
    });
  } catch {
    throw new ApiError("Cannot reach the ClaimGuard server. Please try again.", 0);
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : "Something went wrong.";
    throw new ApiError(detail, response.status);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

export function login(role: LoginRole, username: string, password: string): Promise<CurrentUser> {
  return request("/auth/login", {
    method: "POST",
    body: JSON.stringify({ role, username, password }),
  });
}

export function getCurrentUser(): Promise<CurrentUser> {
  return request("/auth/me");
}

export function logout(): Promise<void> {
  return request("/auth/logout", { method: "POST" });
}

export function getProfile(): Promise<Profile> {
  return request("/me/profile");
}

export function listClaims(): Promise<ClaimSummary[]> {
  return request("/me/claims");
}

export function getClaimProgress(claimId: string): Promise<ClaimProgress> {
  return request(`/me/claims/${claimId}`);
}

export function submitClaim(policyNo: string, files: File[]): Promise<{ claim_id: string }> {
  const form = new FormData();
  form.append("policy_no", policyNo);
  files.forEach((file) => form.append("files", file));
  return request("/me/claims", { method: "POST", body: form });
}

export function getOverview(): Promise<Overview> {
  return request("/public/overview");
}

export type StepResult = "SUCCESS" | "FAILURE" | "NOT_RUN";

export interface Deduction {
  type: "non_covered" | "deductible" | "above_coverage_limit";
  amount: number;
  source: string;
}

export interface ClaimReport {
  workflow_status: WorkflowStatus;
  claim_details: Record<string, string>;
  documents: {
    file_name: string;
    document_type: string;
    read_method: string | null;
    verified: boolean;
    fields_extracted: number;
    error: string | null;
  }[];
  policy_verification: {
    result: StepResult;
    status?: "COVERED" | "NOT_COVERED" | "INSUFFICIENT_EVIDENCE";
    coverage_type?: string | null;
    covered_items?: string[];
    exclusions_triggered?: string[];
    coverage_limit?: string | null;
    policy_evidence?: { section: string; excerpt: string }[];
    note?: string | null;
  };
  ml_verification: {
    result: StepResult;
    status?: "CLEAR" | "INVESTIGATION_REQUIRED";
    model?: string | null;
    note?: string | null;
  };
  claim_evaluation: {
    result: StepResult;
    evaluation_status?: string;
    claimed_amount: string | null;
    estimated_damage_amount?: number | null;
    covered_damage_amount?: number | null;
    deductions?: Deduction[];
    predicted_payable_amount?: number | null;
    coverage_limit?: number | null;
  };
  human_review: {
    status: "PENDING" | "DECIDED";
    decision?: "APPROVED" | "REJECTED" | "REQUEST_MORE_INFORMATION";
    approved_amount?: number | null;
    comments?: string;
  };
}

export interface ClaimReportResponse extends ClaimSummary {
  report: ClaimReport;
}

export function getClaimReport(claimId: string): Promise<ClaimReportResponse> {
  return request(`/me/claims/${claimId}/report`);
}

// ---- Admin dashboards ----

export interface LatencySummary {
  count?: number;
  avg: number | null;
  p95: number | null;
}

export interface PrometheusDashboard {
  source: string;
  collected_at: string;
  requests: { total: number; errors_5xx: number; routes: { route: string; count: number; latency: LatencySummary }[] };
  workflow: { processed: number; completed: number; stopped: number; failures: number; duration: LatencySummary };
  agents: { agent: string; executions: number; failures: number; success_rate: number | null; latency: LatencySummary }[];
  human_decisions: Record<string, number>;
  ml: {
    predictions: Record<string, number>;
    investigation_rate: number | null;
    flagged_without_prediction: number;
    no_prediction_reasons: Record<string, number>;
    latency: LatencySummary;
    errors: Record<string, number>;
    offline_evaluation: { model: string | null; dataset: string | null; metrics: Record<string, number>; note: string };
  };
}

export interface LangSmithDashboard {
  enabled: boolean;
  reason?: string;
  error?: string;
  warning?: string;
  stale?: boolean;
  project?: string;
  project_url?: string | null;
  window_days?: number;
  fetched_at?: string;
  claims?: {
    traces: number;
    errors: number;
    latency: LatencySummary;
    recent: {
      claim_id: string;
      started_at: string | null;
      latency_s: number | null;
      status: string;
      workflow_status: string | null;
      ragas: Record<string, number>;
    }[];
  };
  agents?: { agent: string; runs: number; errors: number; latency: LatencySummary }[];
  llm?: {
    calls: number;
    errors: number;
    latency: LatencySummary;
    tokens: { input: number; output: number; total: number };
    models: Record<string, number>;
  };
}

export type RagasMetricResult = { score?: number; skipped?: string; error?: string; variant?: string };

export interface RagasDashboard {
  available: boolean;
  how_to_run: string;
  latest?: {
    evaluated_at: string;
    samples: number;
    summary: Record<string, { mean: number | null; scored: number; skipped: number; errors: number }>;
    results: { sample_id: string; claim_id: string | null; policy_no: string | null; has_reference: boolean;
               metrics: Record<string, RagasMetricResult> }[];
  };
  history?: { evaluated_at: string; samples: number; means: Record<string, number | null> }[];
}

export function getPrometheusDashboard(): Promise<PrometheusDashboard> {
  return request("/admin/dashboards/prometheus");
}

export function getLangSmithDashboard(): Promise<LangSmithDashboard> {
  return request("/admin/dashboards/langsmith");
}

export function getRagasDashboard(): Promise<RagasDashboard> {
  return request("/admin/dashboards/ragas");
}
