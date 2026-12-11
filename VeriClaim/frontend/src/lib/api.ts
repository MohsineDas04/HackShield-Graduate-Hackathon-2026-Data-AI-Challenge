import type {
  ContractClause,
  DecisionPayload,
  DossierSampleInfo,
  EvidenceStorePayload,
  HealthResponse,
  JobStatusResponse,
  RunBundleDetail,
  RunBundleSummary,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ||
  "http://localhost:8000";

export function apiUrl(path: string): string {
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  return `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(apiUrl(path), {
    ...init,
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail =
          typeof body.detail === "string"
            ? body.detail
            : JSON.stringify(body.detail);
      }
    } catch {
      // keep default status text
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export function checkHealth(): Promise<HealthResponse> {
  return fetchJson<HealthResponse>("/api/health");
}

export async function getContractClauses(): Promise<Record<string, ContractClause>> {
  const data = await fetchJson<{ clauses: ContractClause[] }>("/api/contract");
  const map: Record<string, ContractClause> = {};
  for (const c of data.clauses) {
    map[c.clause_id] = c;
  }
  return map;
}

export function listSampleDossiers(): Promise<DossierSampleInfo[]> {
  return fetchJson<DossierSampleInfo[]>("/api/dossiers");
}

export function listSavedRuns(): Promise<RunBundleSummary[]> {
  return fetchJson<RunBundleSummary[]>("/api/runs");
}

export function getJobStatus(jobId: string): Promise<JobStatusResponse> {
  return fetchJson<JobStatusResponse>(`/api/jobs/${encodeURIComponent(jobId)}`);
}

export function getRunBundle(claimId: string): Promise<RunBundleDetail> {
  return fetchJson<RunBundleDetail>(`/api/runs/${encodeURIComponent(claimId)}`);
}

export async function uploadDossierFiles(
  files: Array<{ file: File; relativePath: string }>,
): Promise<JobStatusResponse> {
  const form = new FormData();
  for (const entry of files) {
    form.append("files", entry.file, entry.relativePath);
  }
  form.append("sync", "false");
  return fetchJson<JobStatusResponse>("/api/analyze/upload", {
    method: "POST",
    body: form,
  });
}

export function analyzeSampleDossier(
  dossierPath: string,
): Promise<JobStatusResponse> {
  return fetchJson<JobStatusResponse>("/api/analyze/dossier", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ dossier_path: dossierPath, sync: false }),
  });
}

export function submitHumanReview(
  claimId: string,
  payload: {
    decision: "covered" | "not_covered" | "undetermined";
    reviewer_name: string;
    reviewer_notes: string;
    adjusted_amount_eur: number | null;
  },
): Promise<RunBundleDetail> {
  return fetchJson<RunBundleDetail>(
    `/api/runs/${encodeURIComponent(claimId)}/review`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
}

export function buildDownloadableReportText(params: {
  claimId: string;
  decision?: DecisionPayload | null;
  evidenceStore?: EvidenceStorePayload | null;
  clauses?: Record<string, ContractClause>;
  letterText?: string;
}): string {
  const { claimId, decision, evidenceStore, clauses = {}, letterText } = params;
  const lines: string[] = [
    "================================================================",
    `VERICLAIM FINAL AUDIT & DECISION REPORT — ${claimId}`,
    "================================================================",
    "",
  ];

  if (decision) {
    lines.push("1. ARBITRATION DECISION");
    lines.push(`   Decision:            ${decision.decision.toUpperCase()}`);
    lines.push(`   Routing:             ${decision.route}`);
    lines.push(
      `   Eligible Settlement: ${(decision.eligible_amount_eur ?? 0).toFixed(2)} EUR`,
    );
    lines.push(
      `   Fraud Score:         ${decision.fraud_score.toFixed(2)} (${decision.fraud_risk ?? "n/a"})`,
    );
    lines.push(`   Confidence:          ${Math.round(decision.confidence * 100)}%`);
    lines.push(`   Citations:           ${decision.citations.join(", ") || "None"}`);
    if (decision.fraud_signals.length > 0) {
      lines.push(`   Fraud Signals:       ${decision.fraud_signals.join(", ")}`);
    }
    lines.push("");
    lines.push("   Explanation:");
    lines.push(`   ${decision.explanation}`);
    lines.push("");
  }

  if (evidenceStore) {
    lines.push("2. AUDITED PROOFS (EVIDENCE STORE)");
    lines.push(`   Consistency Status:  ${evidenceStore.consistency.status}`);
    if (evidenceStore.consistency.issues.length > 0) {
      for (const issue of evidenceStore.consistency.issues) {
        lines.push(`   - Issue: ${issue}`);
      }
    }
    lines.push("");
    for (const ev of evidenceStore.evidences) {
      const ref = ev.source_ref ? ` [${ev.source_ref}]` : "";
      lines.push(
        `   * ${ev.evidence_id} (${ev.source_type}, ${Math.round(ev.confidence * 100)}%)${ref}`,
      );
      lines.push(`     ${ev.claim}`);
    }
    lines.push("");
  }

  const citedClauses = (decision?.citations || []).filter((c) =>
    c.startsWith("C-"),
  );
  if (citedClauses.length > 0) {
    lines.push("3. CITED POLICY CLAUSES");
    for (const cid of citedClauses) {
      const clause = clauses[cid];
      if (clause) {
        lines.push(`   * ${clause.clause_id} — ${clause.title}`);
        lines.push(`     ${clause.text}`);
      }
    }
    lines.push("");
  }

  if (letterText && letterText.trim()) {
    lines.push("4. POLICYHOLDER COMMUNICATION");
    lines.push("----------------------------------------------------------------");
    lines.push(letterText.trim());
    lines.push("");
  }

  return lines.join("\n");
}
