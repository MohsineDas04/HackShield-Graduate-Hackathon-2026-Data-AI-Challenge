export type JobState = "queued" | "running" | "completed" | "failed";
export type PipelineStage =
  | "queued"
  | "phase_1"
  | "phase_2"
  | "phase_3"
  | "phase_4"
  | "preparing"
  | "completed"
  | "failed";

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  llm_configured: boolean;
}

export interface ContractClause {
  clause_id: string;
  title: string;
  text: string;
}

export interface DossierSampleInfo {
  phase: string;
  category: string;
  name: string;
  claim_id: string | null;
  dossier_path: string;
  image_count: number;
  has_pdf: boolean;
  has_audio: boolean;
}

export interface MediaFileRef {
  filename: string;
  relative_path: string;
  kind: "image" | "pdf" | "text" | "audio" | "json" | "other";
  url: string;
  size_bytes: number;
}

export interface EvidenceItem {
  evidence_id: string;
  source_type: "form" | "image" | "pdf" | "audio" | "contract";
  source_ref?: string;
  claim: string;
  confidence: number;
  attributes: Record<string, unknown>;
}

export interface EvidenceStorePayload {
  claim_id: string;
  domain: string;
  evidences: EvidenceItem[];
  fraud: {
    score: number;
    signals: string[];
  };
  consistency: {
    status: "consistent" | "ambiguous" | "inconsistent";
    issues: string[];
  };
}

export interface DecisionPayload {
  claim_id: string;
  decision: "covered" | "not_covered" | "undetermined";
  route: "automatic" | "human_review" | "fraud_review";
  fraud_score: number;
  fraud_risk?: string;
  fraud_signals: string[];
  eligible_amount_eur?: number;
  citations: string[];
  confidence: number;
  needs_human_review: boolean;
  explanation: string;
  error_state?: string;
  letter_draft?: string;
}

export interface SettlementLetterPayload {
  subject: string;
  recipient_claim_id: string;
  letter_type: "settlement_approval" | "coverage_denial" | "pending_review";
  payout_amount_eur: number;
  cited_clauses: string[];
  body: string;
}

export interface PipelineOutput {
  status: string;
  claim_id: string;
  phase_1: {
    claim_path: string;
    policy_id: string;
    attachments_verified: number;
    attachment_paths: string[];
    classification: {
      domain: string;
      confidence: number;
      proof: string;
    };
    domain_mismatch: boolean;
  };
  phase_2: {
    images: EvidenceItem[];
    documents: EvidenceItem[];
    audio: EvidenceItem[];
  };
  phase_3?: {
    contract_reasoning: {
      policy_checks: Record<string, unknown>;
      applicable_clause_ids: string[];
      proof: string;
    };
    verified_clauses: Record<string, ContractClause>;
    fraud: {
      score: number;
      risk_level: string;
      signals: string[];
      signal_details: Array<{
        signal: string;
        weight: number;
        evidence_ids: string[];
        proof: string;
      }>;
      requires_fraud_review: boolean;
    };
    consistency: {
      status: "consistent" | "ambiguous" | "inconsistent";
      issues: Array<{
        code: string;
        severity: string;
        evidence_ids: string[];
        proof: string;
      }>;
    };
    evidence_store: EvidenceStorePayload;
    evidence_store_validated: boolean;
  };
  phase_4?: {
    decision: DecisionPayload;
    letter?: SettlementLetterPayload;
    metrics?: Record<string, unknown>;
    bundle_paths?: Record<string, string>;
  };
}

export interface JobStatusResponse {
  job_id: string;
  status: JobState;
  current_stage: PipelineStage;
  progress_pct: number;
  message: string;
  claim_id: string | null;
  dossier_path: string;
  error_state: string | null;
  error_detail: string | null;
  created_at: string;
  updated_at: string;
  files: MediaFileRef[];
  result: PipelineOutput | null;
}

export interface RunBundleSummary {
  claim_id: string;
  decision: string;
  route: string;
  eligible_amount_eur: number | null;
  fraud_score: number;
  consistency_status: string;
  letter_type: string | null;
  human_reviewed: boolean;
  updated_at: string;
}

export interface HumanReviewRecord {
  claim_id: string;
  decision: "covered" | "not_covered" | "undetermined";
  reviewer_name: string;
  reviewer_notes: string;
  adjusted_amount_eur: number | null;
  reviewed_at: string;
}

export interface RunBundleDetail {
  claim_id: string;
  evidence_store: EvidenceStorePayload;
  decision: DecisionPayload;
  metrics: Record<string, unknown>;
  settlement_letter_text: string;
  human_review: HumanReviewRecord | null;
  files: MediaFileRef[];
  bundle_files: MediaFileRef[];
}
