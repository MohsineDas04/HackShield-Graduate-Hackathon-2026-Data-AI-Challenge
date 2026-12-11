"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  apiUrl,
  buildDownloadableReportText,
  getContractClauses,
  getJobStatus,
  getRunBundle,
  submitHumanReview,
} from "@/lib/api";
import type {
  ContractClause,
  DecisionPayload,
  EvidenceItem,
  EvidenceStorePayload,
  HumanReviewRecord,
  MediaFileRef,
  PipelineOutput,
} from "@/lib/types";
import { AmbientEffects } from "./AmbientEffects";
import { PartnerHeader } from "./PartnerHeader";

interface ResultsViewProps {
  mode: "job" | "run";
  identifier: string;
}

interface NormalizedResults {
  claimId: string;
  domainMismatch: boolean;
  detectedDomain?: string;
  domainProof?: string;
  decision: DecisionPayload | null;
  evidenceStore: EvidenceStorePayload | null;
  clauses: Record<string, ContractClause>;
  letterText: string;
  letterType?: string;
  files: MediaFileRef[];
  bundleFiles: MediaFileRef[];
  humanReview: HumanReviewRecord | null;
}

function decisionMeta(
  decision: DecisionPayload | null,
  domainMismatch: boolean,
  detectedDomain?: string,
) {
  if (domainMismatch) {
    return {
      badge: "Domain Mismatch",
      badgeClass: "bg-amber-600 text-white",
      headline: `Non-automotive claim detected (${detectedDomain || "other"})`,
      subtitle:
        "This submission was classified outside automotive insurance and halted before arbitration.",
    };
  }
  if (!decision) {
    return {
      badge: "Processed",
      badgeClass: "bg-light-primary text-white",
      headline: "Verification completed",
      subtitle: "Review the extracted findings below.",
    };
  }
  if (decision.decision === "covered") {
    const amt = (decision.eligible_amount_eur ?? 0).toFixed(2);
    return {
      badge: "Approved",
      badgeClass:
        "bg-gradient-to-r from-gradient-start via-gradient-mid to-gradient-end text-white",
      headline:
        (decision.eligible_amount_eur ?? 0) > 0
          ? `Covered — ${amt} EUR net settlement`
          : "Covered — Below policy deductible (0.00 EUR payable)",
      subtitle: decision.explanation,
    };
  }
  if (decision.decision === "not_covered") {
    return {
      badge: "Not Covered",
      badgeClass: "bg-zinc-900 text-white",
      headline: "Coverage declined under policy terms",
      subtitle: decision.explanation,
    };
  }
  if (decision.route === "fraud_review") {
    return {
      badge: "Specialist Verification",
      badgeClass: "bg-amber-700 text-white",
      headline: "Held for complementary verification",
      subtitle: decision.explanation,
    };
  }
  return {
    badge: "Human Review",
    badgeClass: "bg-light-primary text-white",
    headline: "Routed for claims adjuster review",
    subtitle: decision.explanation,
  };
}

function triggerDownload(filename: string, content: string, mime = "text/plain") {
  const blob = new Blob([content], { type: `${mime};charset=utf-8` });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export function ResultsView({ mode, identifier }: ResultsViewProps) {
  const [data, setData] = useState<NormalizedResults | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const requestKey = `${mode}:${identifier}`;
  const loading = loadedKey !== requestKey;

  const [lightboxIdx, setLightboxIdx] = useState<number | null>(null);
  const [proofFilter, setProofFilter] = useState<"all" | "cited">("all");
  const [copied, setCopied] = useState(false);

  // Human review drawer state
  const [reviewOpen, setReviewOpen] = useState(false);
  const [reviewerName, setReviewerName] = useState("");
  const [reviewerNotes, setReviewerNotes] = useState("");
  const [reviewDecision, setReviewDecision] = useState<
    "covered" | "not_covered" | "undetermined"
  >("covered");
  const [adjustedAmount, setAdjustedAmount] = useState("");
  const [savingReview, setSavingReview] = useState(false);

  useEffect(() => {
    let active = true;

    const load = async () => {
      try {
        const contractMap = await getContractClauses().catch(() => ({}));
        if (mode === "job") {
          const job = await getJobStatus(identifier);
          if (!active) return;
          if (job.status === "failed") {
            throw new Error(job.error_detail || "Dossier analysis failed.");
          }
          const res = job.result as PipelineOutput | null;
          if (!res) {
            throw new Error("Analysis is still running or returned no result.");
          }
          const verifiedClauses: Record<string, ContractClause> = {
            ...contractMap,
            ...(res.phase_3?.verified_clauses || {}),
          };
          const letterObj = res.phase_4?.letter;
          const letterText =
            res.phase_4?.decision?.letter_draft ||
            (letterObj ? `Subject: ${letterObj.subject}\n\n${letterObj.body}` : "");

          setError(null);
          setData({
            claimId: res.claim_id,
            domainMismatch: Boolean(res.phase_1?.domain_mismatch),
            detectedDomain: res.phase_1?.classification?.domain,
            domainProof: res.phase_1?.classification?.proof,
            decision: res.phase_4?.decision || null,
            evidenceStore: res.phase_3?.evidence_store || null,
            clauses: verifiedClauses,
            letterText,
            letterType: letterObj?.letter_type,
            files: job.files || [],
            bundleFiles: [],
            humanReview: null,
          });
        } else {
          const bundle = await getRunBundle(identifier);
          if (!active) return;
          setError(null);
          setData({
            claimId: bundle.claim_id,
            domainMismatch: false,
            decision: bundle.decision,
            evidenceStore: bundle.evidence_store,
            clauses: contractMap,
            letterText:
              bundle.settlement_letter_text ||
              bundle.decision.letter_draft ||
              "",
            letterType:
              typeof bundle.metrics?.letter_type === "string"
                ? bundle.metrics.letter_type
                : undefined,
            files: bundle.files || [],
            bundleFiles: bundle.bundle_files || [],
            humanReview: bundle.human_review,
          });
        }
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : "Could not load claim results.",
        );
      } finally {
        if (active) setLoadedKey(requestKey);
      }
    };

    void load();
    return () => {
      active = false;
    };
  }, [mode, identifier, requestKey]);

  const images = useMemo(
    () => (data?.files || []).filter((f) => f.kind === "image"),
    [data],
  );
  const docs = useMemo(
    () =>
      (data?.files || []).filter((f) => f.kind === "pdf" || f.kind === "text"),
    [data],
  );
  const audios = useMemo(
    () => (data?.files || []).filter((f) => f.kind === "audio"),
    [data],
  );

  // Match each image file with its Phase 2 AI visual evidence item if available
  const imageEvidenceByName = useMemo(() => {
    const map = new Map<string, EvidenceItem>();
    for (const ev of data?.evidenceStore?.evidences || []) {
      if (ev.source_type === "image" && ev.source_ref) {
        const base = ev.source_ref.split("/").pop() || ev.source_ref;
        map.set(base, ev);
      }
    }
    return map;
  }, [data]);

  const citedSet = useMemo(
    () => new Set(data?.decision?.citations || []),
    [data],
  );

  const visibleEvidences = useMemo(() => {
    const all = (data?.evidenceStore?.evidences || []).filter(
      (ev) => !ev.evidence_id.startsWith("ev-contract-"),
    );
    if (proofFilter === "cited") {
      return all.filter((ev) => citedSet.has(ev.evidence_id));
    }
    return all;
  }, [data, proofFilter, citedSet]);

  const citedClauses = useMemo(() => {
    const ids = (data?.decision?.citations || []).filter((c) =>
      c.startsWith("C-"),
    );
    return ids
      .map((cid) => data?.clauses[cid])
      .filter((c): c is ContractClause => Boolean(c));
  }, [data]);

  const closeLightbox = useCallback(() => setLightboxIdx(null), []);
  const prevImage = useCallback(() => {
    if (images.length === 0) return;
    setLightboxIdx((cur) =>
      cur === null ? 0 : (cur - 1 + images.length) % images.length,
    );
  }, [images.length]);
  const nextImage = useCallback(() => {
    if (images.length === 0) return;
    setLightboxIdx((cur) => (cur === null ? 0 : (cur + 1) % images.length));
  }, [images.length]);

  useEffect(() => {
    if (lightboxIdx === null) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeLightbox();
      if (e.key === "ArrowLeft") prevImage();
      if (e.key === "ArrowRight") nextImage();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [lightboxIdx, closeLightbox, prevImage, nextImage]);

  const handleDownloadFullReport = () => {
    if (!data) return;
    const report = buildDownloadableReportText({
      claimId: data.claimId,
      decision: data.decision,
      evidenceStore: data.evidenceStore,
      clauses: data.clauses,
      letterText: data.letterText,
    });
    triggerDownload(`${data.claimId}-vericlaim-report.txt`, report);
  };

  const handleDownloadLetter = () => {
    if (!data?.letterText) return;
    triggerDownload(`${data.claimId}-settlement-letter.txt`, data.letterText);
  };

  const handleDownloadDecisionJson = () => {
    if (!data?.decision) return;
    triggerDownload(
      `${data.claimId}-decision.json`,
      JSON.stringify(data.decision, null, 2),
      "application/json",
    );
  };

  const handleCopyLetter = async () => {
    if (!data?.letterText) return;
    try {
      await navigator.clipboard.writeText(data.letterText);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // clipboard unavailable
    }
  };

  const handleReviewSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!data || !reviewerName.trim() || !reviewerNotes.trim()) return;
    setSavingReview(true);
    try {
      const parsedAmt =
        adjustedAmount.trim() === "" ? null : Number(adjustedAmount);
      const updated = await submitHumanReview(data.claimId, {
        decision: reviewDecision,
        reviewer_name: reviewerName.trim(),
        reviewer_notes: reviewerNotes.trim(),
        adjusted_amount_eur:
          parsedAmt !== null && !Number.isNaN(parsedAmt) ? parsedAmt : null,
      });
      setData((prev) =>
        prev
          ? {
              ...prev,
              decision: updated.decision,
              humanReview: updated.human_review,
            }
          : prev,
      );
      setReviewOpen(false);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to save human review.",
      );
    } finally {
      setSavingReview(false);
    }
  };

  if (loading) {
    return (
      <main className="min-h-screen bg-light-background flex flex-col items-center justify-center gap-4 px-6">
        <PartnerHeader variant="compact" animated={false} />
        <p className="text-sm text-light-on-surface-variant">
          Loading verification report...
        </p>
      </main>
    );
  }

  if (error || !data) {
    return (
      <main className="min-h-screen bg-light-background flex flex-col items-center justify-center gap-6 px-6">
        <PartnerHeader variant="compact" animated={false} />
        <div
          style={{ borderRadius: "15px" }}
          className="max-w-lg w-full border border-red-200 bg-light-surface p-6 text-center space-y-4"
        >
          <h1 className="font-headline text-xl font-semibold">
            Report unavailable
          </h1>
          <p className="text-sm text-light-on-surface-variant">
            {error || "No claim report found."}
          </p>
          <Link
            href="/"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-gradient-to-r from-gradient-start via-gradient-mid to-gradient-end text-white text-sm font-medium"
          >
            <span className="material-symbols-outlined text-[18px]">
              arrow_back
            </span>
            Return to upload
          </Link>
        </div>
      </main>
    );
  }

  const meta = decisionMeta(
    data.decision,
    data.domainMismatch,
    data.detectedDomain,
  );
  const currentLightboxFile =
    lightboxIdx !== null ? images[lightboxIdx] : null;
  const currentLightboxEv = currentLightboxFile
    ? imageEvidenceByName.get(currentLightboxFile.filename)
    : undefined;

  return (
    <main className="relative min-h-screen w-full bg-light-background pb-16 overflow-x-hidden">
      <AmbientEffects mode="snow" count={18} />

      {/* Top Navigation & Primary Download Report Bar */}
      <header className="sticky top-0 z-30 border-b border-light-outline-variant bg-light-background/90 backdrop-blur-md">
        <div className="max-w-4xl mx-auto px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <PartnerHeader variant="compact" animated={false} />
            <span className="hidden sm:inline-block h-5 w-px bg-light-outline-variant" />
            <span className="font-mono text-xs px-2.5 py-1 rounded-full bg-light-surface-container text-light-primary font-medium">
              {data.claimId}
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-light-outline-variant bg-light-surface text-sm font-medium text-light-on-surface hover:bg-light-surface-container-low transition-colors"
            >
              <span className="material-symbols-outlined text-[18px]">
                dashboard
              </span>
              Dashboard
            </Link>
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-light-outline-variant bg-light-surface text-sm font-medium text-light-on-surface hover:bg-light-surface-container-low transition-colors"
            >
              <span className="material-symbols-outlined text-[18px]">
                add_circle
              </span>
              New dossier
            </Link>
            <button
              type="button"
              onClick={handleDownloadFullReport}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-gradient-to-r from-gradient-start via-gradient-mid to-gradient-end text-light-on-primary text-sm font-medium hover:opacity-95 transition-opacity cursor-pointer"
            >
              <span className="material-symbols-outlined text-[18px]">
                download
              </span>
              Download report
            </button>
          </div>
        </div>
      </header>

      <div className="relative z-10 max-w-4xl mx-auto px-6 pt-8 flex flex-col gap-6">
        {/* 1. Taken Decision Card */}
        <section
          aria-label="Taken decision"
          style={{ borderRadius: "15px" }}
          className="anim-reveal w-full border border-light-outline-variant bg-light-surface p-6 flex flex-col gap-5"
        >
          <header className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-light-outline-variant">
            <h1 className="text-xs font-medium uppercase tracking-wider text-light-on-surface-variant">
              Taken decision
            </h1>
            <span
              className={`text-xs font-medium px-3 py-1 rounded-full ${meta.badgeClass}`}
            >
              {meta.badge}
            </span>
          </header>

          <div className="space-y-2">
            <h2 className="font-headline text-2xl font-semibold text-light-on-surface text-balance">
              {meta.headline}
            </h2>
            <p className="text-sm leading-relaxed text-light-on-surface-variant max-w-3xl text-pretty">
              {data.domainMismatch ? data.domainProof || meta.subtitle : meta.subtitle}
            </p>
          </div>

          {data.decision && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
              <div className="p-3.5 rounded-xl bg-light-surface-container-low border border-light-outline-variant/70">
                <div className="text-[11px] uppercase tracking-wider text-light-on-surface-variant">
                  Net Settlement
                </div>
                <div className="font-mono text-lg font-semibold text-light-on-surface mt-0.5 tabular-nums">
                  {(data.decision.eligible_amount_eur ?? 0).toFixed(2)} EUR
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-light-surface-container-low border border-light-outline-variant/70">
                <div className="text-[11px] uppercase tracking-wider text-light-on-surface-variant">
                  Routing
                </div>
                <div className="font-mono text-sm font-medium text-light-primary mt-1 capitalize">
                  {data.decision.route.replace("_", " ")}
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-light-surface-container-low border border-light-outline-variant/70">
                <div className="text-[11px] uppercase tracking-wider text-light-on-surface-variant">
                  Fraud Risk
                </div>
                <div className="font-mono text-sm font-medium text-light-on-surface mt-1 tabular-nums">
                  {data.decision.fraud_score.toFixed(2)}{" "}
                  <span className="text-xs text-light-on-surface-variant">
                    ({data.decision.fraud_risk || "low"})
                  </span>
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-light-surface-container-low border border-light-outline-variant/70">
                <div className="text-[11px] uppercase tracking-wider text-light-on-surface-variant">
                  Confidence
                </div>
                <div className="font-mono text-lg font-semibold text-light-on-surface mt-0.5 tabular-nums">
                  {Math.round(data.decision.confidence * 100)}%
                </div>
              </div>
            </div>
          )}

          {/* Consistency / Fraud Signals Strip */}
          {data.evidenceStore &&
            (data.evidenceStore.fraud.signals.length > 0 ||
              data.evidenceStore.consistency.issues.length > 0) && (
              <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4 space-y-2">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-900">
                  <span className="material-symbols-outlined text-[16px]">
                    info
                  </span>
                  Audit Flags ({data.evidenceStore.consistency.status})
                </div>
                {data.evidenceStore.fraud.signals.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {data.evidenceStore.fraud.signals.map((sig) => (
                      <span
                        key={sig}
                        className="font-mono text-xs px-2 py-0.5 rounded bg-white border border-amber-200 text-amber-900"
                      >
                        {sig}
                      </span>
                    ))}
                  </div>
                )}
                {data.evidenceStore.consistency.issues.length > 0 && (
                  <ul className="space-y-1 text-xs text-amber-950 list-disc pl-4">
                    {data.evidenceStore.consistency.issues.map((issue, i) => (
                      <li key={i}>{issue}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}

          {/* Human Adjuster Sign-Off Notice or Trigger */}
          {data.humanReview && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-950 flex flex-col gap-1">
              <div className="font-semibold flex items-center gap-1.5">
                <span className="material-symbols-outlined text-[16px]">
                  verified_user
                </span>
                Human Adjuster Sign-Off — {data.humanReview.reviewer_name}
              </div>
              <p>{data.humanReview.reviewer_notes}</p>
            </div>
          )}

          {data.decision?.needs_human_review && !data.humanReview && (
            <div className="pt-1">
              <button
                type="button"
                onClick={() => setReviewOpen((v) => !v)}
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-light-primary-container/40 bg-light-surface-container-low text-xs font-medium text-light-primary hover:bg-light-surface-container transition-colors cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px]">
                  rate_review
                </span>
                {reviewOpen ? "Hide adjuster decision" : "Record adjuster decision"}
              </button>

              {reviewOpen && (
                <form
                  onSubmit={handleReviewSubmit}
                  className="mt-3 p-4 rounded-xl border border-light-outline-variant bg-light-surface-container-low/50 space-y-3"
                >
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <input
                      type="text"
                      required
                      placeholder="Adjuster name"
                      value={reviewerName}
                      onChange={(e) => setReviewerName(e.target.value)}
                      className="px-3 py-2 rounded-lg border border-light-outline-variant bg-white text-sm"
                    />
                    <select
                      value={reviewDecision}
                      onChange={(e) =>
                        setReviewDecision(
                          e.target.value as
                            | "covered"
                            | "not_covered"
                            | "undetermined",
                        )
                      }
                      className="px-3 py-2 rounded-lg border border-light-outline-variant bg-white text-sm"
                    >
                      <option value="covered">Covered</option>
                      <option value="not_covered">Not Covered</option>
                      <option value="undetermined">Keep Pending</option>
                    </select>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      placeholder="Adjusted payout EUR (optional)"
                      value={adjustedAmount}
                      onChange={(e) => setAdjustedAmount(e.target.value)}
                      className="px-3 py-2 rounded-lg border border-light-outline-variant bg-white text-sm font-mono"
                    />
                  </div>
                  <textarea
                    required
                    rows={2}
                    placeholder="Adjuster justification notes..."
                    value={reviewerNotes}
                    onChange={(e) => setReviewerNotes(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-light-outline-variant bg-white text-sm"
                  />
                  <button
                    type="submit"
                    disabled={savingReview}
                    className="px-4 py-2 rounded-lg bg-light-primary text-white text-xs font-medium hover:opacity-95 disabled:opacity-50 cursor-pointer"
                  >
                    {savingReview ? "Saving..." : "Save Adjuster Sign-Off"}
                  </button>
                </form>
              )}
            </div>
          )}
        </section>

        {/* 2. Images & Attachments Gallery (with Lightbox Navigation) */}
        {(images.length > 0 || docs.length > 0 || audios.length > 0) && (
          <section
            aria-label="Images and attachments"
            style={{ borderRadius: "15px" }}
            className="anim-reveal w-full border border-light-outline-variant bg-light-surface p-6 flex flex-col gap-5"
          >
            <header className="flex items-center justify-between gap-2 pb-3 border-b border-light-outline-variant">
              <h2 className="text-xs font-medium uppercase tracking-wider text-light-on-surface-variant">
                Images &amp; Attachments
              </h2>
              <span className="font-mono text-xs text-light-on-surface-variant tabular-nums">
                {images.length} photo{images.length === 1 ? "" : "s"}
                {docs.length > 0 ? ` · ${docs.length} doc` : ""}
                {audios.length > 0 ? ` · ${audios.length} audio` : ""}
              </span>
            </header>

            {images.length > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
                {images.map((img, idx) => {
                  const ev = imageEvidenceByName.get(img.filename);
                  const zone = ev?.attributes?.zone
                    ? String(ev.attributes.zone).replaceAll("_", " ")
                    : null;
                  const severity = ev?.attributes?.severity
                    ? String(ev.attributes.severity)
                    : null;

                  return (
                    <figure
                      key={img.relative_path}
                      className="group flex flex-col gap-2"
                    >
                      <button
                        type="button"
                        onClick={() => setLightboxIdx(idx)}
                        className="relative w-full aspect-[4/3] overflow-hidden rounded-lg border border-light-outline-variant bg-light-surface-container-low focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-light-primary-container cursor-pointer"
                      >
                        <img
                          src={apiUrl(img.url)}
                          alt={img.filename}
                          className="w-full h-full object-cover transition-transform duration-200 group-hover:scale-[1.03]"
                        />
                        <span className="absolute bottom-2 right-2 px-2 py-0.5 rounded bg-black/65 text-white text-[11px] font-mono opacity-0 group-hover:opacity-100 transition-opacity">
                          Inspect
                        </span>
                      </button>
                      <figcaption className="flex flex-col gap-0.5">
                        <span className="font-mono text-xs text-light-on-surface break-words">
                          {img.filename}
                        </span>
                        {(zone || severity) && (
                          <span className="text-[11px] text-light-on-surface-variant capitalize">
                            {[zone, severity].filter(Boolean).join(" · ")}
                          </span>
                        )}
                      </figcaption>
                    </figure>
                  );
                })}
              </div>
            )}

            {/* Supporting PDFs / TXT & Audio Player */}
            {(docs.length > 0 || audios.length > 0) && (
              <div className="flex flex-col gap-3 pt-2 border-t border-light-outline-variant">
                {docs.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {docs.map((doc) => (
                      <a
                        key={doc.relative_path}
                        href={apiUrl(doc.url)}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-light-outline-variant bg-light-surface-container-low text-xs font-mono text-light-on-surface hover:border-light-primary-container transition-colors"
                      >
                        <span className="material-symbols-outlined text-[16px] text-light-primary">
                          description
                        </span>
                        {doc.filename}
                      </a>
                    ))}
                  </div>
                )}
                {audios.map((aud) => (
                  <div
                    key={aud.relative_path}
                    className="p-3 rounded-xl border border-light-outline-variant bg-light-surface-container-low flex flex-wrap items-center justify-between gap-3"
                  >
                    <div className="flex items-center gap-2 font-mono text-xs text-light-on-surface">
                      <span className="material-symbols-outlined text-[18px] text-light-primary">
                        graphic_eq
                      </span>
                      {aud.filename}
                    </div>
                    <audio
                      controls
                      preload="metadata"
                      src={apiUrl(aud.url)}
                      className="h-9 max-w-full"
                    />
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* 3. Proofs & Cited Clauses */}
        {data.evidenceStore && (
          <section
            aria-label="Proofs"
            style={{ borderRadius: "15px" }}
            className="anim-reveal w-full border border-light-outline-variant bg-light-surface p-6 flex flex-col gap-5"
          >
            <header className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-light-outline-variant">
              <div className="flex items-center gap-2.5">
                <h2 className="text-xs font-medium uppercase tracking-wider text-light-on-surface-variant">
                  Proofs
                </h2>
                <span className="font-mono text-xs text-light-on-surface-variant tabular-nums">
                  {visibleEvidences.length} items
                </span>
              </div>

              <div className="inline-flex rounded-full border border-light-outline-variant bg-light-surface-container-low p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setProofFilter("all")}
                  className={`px-3 py-1 rounded-full transition-colors cursor-pointer ${
                    proofFilter === "all"
                      ? "bg-light-primary text-white"
                      : "text-light-on-surface-variant hover:text-light-on-surface"
                  }`}
                >
                  All proofs
                </button>
                <button
                  type="button"
                  onClick={() => setProofFilter("cited")}
                  className={`px-3 py-1 rounded-full transition-colors cursor-pointer ${
                    proofFilter === "cited"
                      ? "bg-light-primary text-white"
                      : "text-light-on-surface-variant hover:text-light-on-surface"
                  }`}
                >
                  Cited only
                </button>
              </div>
            </header>

            <ul className="divide-y divide-light-outline-variant">
              {visibleEvidences.map((ev) => {
                const isCited = citedSet.has(ev.evidence_id);
                return (
                  <li
                    key={ev.evidence_id}
                    className="py-3.5 first:pt-0 last:pb-0 flex flex-col gap-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-mono text-xs font-medium px-2 py-0.5 rounded bg-light-surface-container text-light-primary">
                          {ev.evidence_id}
                        </span>
                        <span className="text-[11px] uppercase tracking-wider text-light-on-surface-variant">
                          {ev.source_type}
                        </span>
                        {isCited && (
                          <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                            Cited
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2 font-mono text-xs text-light-outline">
                        {ev.source_ref && (
                          <span className="text-light-primary break-all">
                            {ev.source_ref}
                          </span>
                        )}
                        <span className="tabular-nums">
                          {Math.round(ev.confidence * 100)}%
                        </span>
                      </div>
                    </div>
                    <p className="text-sm text-light-on-surface-variant leading-relaxed text-pretty">
                      {ev.claim}
                    </p>
                  </li>
                );
              })}
            </ul>

            {/* Cited Contract Clauses Verbatim */}
            {citedClauses.length > 0 && (
              <div className="pt-4 border-t border-light-outline-variant space-y-3">
                <h3 className="text-xs font-medium uppercase tracking-wider text-light-on-surface-variant">
                  Cited Policy Clauses
                </h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {citedClauses.map((clause) => (
                    <div
                      key={clause.clause_id}
                      className="p-3.5 rounded-xl border border-light-outline-variant bg-light-surface-container-low/60 space-y-1"
                    >
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-light-primary">
                          {clause.clause_id}
                        </span>
                        <span className="text-xs font-semibold text-light-on-surface">
                          {clause.title}
                        </span>
                      </div>
                      <p className="text-xs text-light-on-surface-variant leading-relaxed">
                        {clause.text}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>
        )}

        {/* 4. Policyholder Letter & Artifact Downloads */}
        {data.letterText && (
          <section
            aria-label="Policyholder communication"
            style={{ borderRadius: "15px" }}
            className="anim-reveal w-full border border-light-outline-variant bg-light-surface p-6 flex flex-col gap-4"
          >
            <header className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-light-outline-variant">
              <div className="flex items-center gap-2">
                <h2 className="text-xs font-medium uppercase tracking-wider text-light-on-surface-variant">
                  Policyholder Letter
                </h2>
                {data.letterType && (
                  <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-light-surface-container text-light-primary">
                    {data.letterType}
                  </span>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={handleCopyLetter}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-light-outline-variant bg-light-surface text-xs font-medium text-light-on-surface hover:bg-light-surface-container-low cursor-pointer"
                >
                  <span className="material-symbols-outlined text-[15px]">
                    {copied ? "check" : "content_copy"}
                  </span>
                  {copied ? "Copied" : "Copy"}
                </button>
                <button
                  type="button"
                  onClick={handleDownloadLetter}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-light-outline-variant bg-light-surface text-xs font-medium text-light-on-surface hover:bg-light-surface-container-low cursor-pointer"
                >
                  <span className="material-symbols-outlined text-[15px]">
                    description
                  </span>
                  Letter (.txt)
                </button>
                {data.decision && (
                  <button
                    type="button"
                    onClick={handleDownloadDecisionJson}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-light-outline-variant bg-light-surface text-xs font-medium text-light-on-surface hover:bg-light-surface-container-low cursor-pointer"
                  >
                    <span className="material-symbols-outlined text-[15px]">
                      data_object
                    </span>
                    decision.json
                  </button>
                )}
              </div>
            </header>

            <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-light-on-surface bg-light-surface-container-low/60 border border-light-outline-variant/70 rounded-xl p-5">
              {data.letterText}
            </pre>
          </section>
        )}
      </div>

      {/* Image Navigation Lightbox Modal */}
      {currentLightboxFile && lightboxIdx !== null && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Image preview"
          onClick={(e) => {
            if (e.target === e.currentTarget) closeLightbox();
          }}
          className="fixed inset-0 z-50 bg-light-background/90 backdrop-blur-sm flex items-center justify-center p-4 sm:p-8"
        >
          <div
            style={{ borderRadius: "15px" }}
            className="w-full max-w-4xl border border-light-outline-variant bg-light-surface p-5 flex flex-col gap-4 shadow-xl"
          >
            <div className="flex items-center justify-between gap-4">
              <div className="flex items-center gap-3 min-w-0">
                <span className="font-mono text-xs px-2 py-0.5 rounded bg-light-surface-container text-light-primary tabular-nums shrink-0">
                  {lightboxIdx + 1} / {images.length}
                </span>
                <span className="font-mono text-sm text-light-on-surface truncate">
                  {currentLightboxFile.filename}
                </span>
              </div>
              <button
                type="button"
                onClick={closeLightbox}
                aria-label="Close preview"
                className="inline-flex items-center justify-center w-9 h-9 rounded-lg border border-light-outline-variant bg-light-surface text-light-on-surface hover:bg-light-surface-container-low cursor-pointer"
              >
                <span className="material-symbols-outlined text-[18px]">
                  close
                </span>
              </button>
            </div>

            <div className="relative flex items-center justify-center bg-light-surface-container-low rounded-xl overflow-hidden min-h-[280px]">
              {images.length > 1 && (
                <button
                  type="button"
                  onClick={prevImage}
                  aria-label="Previous image"
                  className="absolute left-3 z-10 w-10 h-10 rounded-full bg-white/90 border border-light-outline-variant flex items-center justify-center text-light-on-surface hover:bg-white shadow-sm cursor-pointer"
                >
                  <span className="material-symbols-outlined text-[22px]">
                    chevron_left
                  </span>
                </button>
              )}

              <img
                src={apiUrl(currentLightboxFile.url)}
                alt={currentLightboxFile.filename}
                className="max-h-[65vh] w-auto object-contain"
              />

              {images.length > 1 && (
                <button
                  type="button"
                  onClick={nextImage}
                  aria-label="Next image"
                  className="absolute right-3 z-10 w-10 h-10 rounded-full bg-white/90 border border-light-outline-variant flex items-center justify-center text-light-on-surface hover:bg-white shadow-sm cursor-pointer"
                >
                  <span className="material-symbols-outlined text-[22px]">
                    chevron_right
                  </span>
                </button>
              )}
            </div>

            {currentLightboxEv && (
              <div className="p-3.5 rounded-xl bg-light-surface-container-low border border-light-outline-variant/80 text-xs space-y-1">
                <div className="flex flex-wrap items-center gap-2 font-mono text-light-primary">
                  <span>{currentLightboxEv.evidence_id}</span>
                  {Boolean(currentLightboxEv.attributes?.zone) && (
                    <span>
                      · {String(currentLightboxEv.attributes.zone).replaceAll("_", " ")}
                    </span>
                  )}
                  {Boolean(currentLightboxEv.attributes?.severity) && (
                    <span>· {String(currentLightboxEv.attributes.severity)}</span>
                  )}
                  {currentLightboxEv.attributes?.estimated_cost_eur !== undefined && (
                    <span>
                      · ~{Number(currentLightboxEv.attributes.estimated_cost_eur).toFixed(0)} EUR
                    </span>
                  )}
                </div>
                <p className="text-light-on-surface-variant leading-relaxed">
                  {currentLightboxEv.claim}
                </p>
              </div>
            )}
          </div>
        </div>
      )}
    </main>
  );
}
