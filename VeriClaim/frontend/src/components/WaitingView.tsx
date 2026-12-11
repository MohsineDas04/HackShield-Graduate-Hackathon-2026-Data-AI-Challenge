"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { getJobStatus } from "@/lib/api";
import { upsertLocalEntry } from "@/lib/historyStore";
import type { JobStatusResponse, PipelineStage } from "@/lib/types";
import { AmbientEffects } from "./AmbientEffects";
import { PartnerHeader } from "./PartnerHeader";

interface WaitingViewProps {
  jobId: string;
}

const STEPS = [
  {
    key: "validation",
    label: "Validation",
    subtitle: "Checking dossier schema, policy link & domain",
  },
  {
    key: "analyzation",
    label: "Analyzation",
    subtitle: "Inspecting photos, PDFs & audio statements",
  },
  {
    key: "arbitration",
    label: "Arbitration",
    subtitle: "Evaluating policy clauses, fraud risk & verdict",
  },
  {
    key: "preparing",
    label: "Preparing results",
    subtitle: "Drafting policyholder letter & report bundle",
  },
] as const;

function stageToStepIndex(stage: PipelineStage): number {
  switch (stage) {
    case "queued":
    case "phase_1":
      return 0;
    case "phase_2":
      return 1;
    case "phase_3":
    case "phase_4":
      return 2;
    case "preparing":
      return 3;
    case "completed":
      return 4;
    default:
      return 0;
  }
}

export function WaitingView({ jobId }: WaitingViewProps) {
  const router = useRouter();
  const [job, setJob] = useState<JobStatusResponse | null>(null);
  const [pollError, setPollError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const poll = async () => {
      try {
        const status = await getJobStatus(jobId);
        if (!active) return;
        setJob(status);
        setPollError(null);

        if (status.status === "completed") {
          const dec = status.result?.phase_4?.decision;
          const es = status.result?.phase_3?.evidence_store;
          upsertLocalEntry({
            id: `job-${jobId}`,
            jobId,
            claimId: status.claim_id,
            status: "completed",
            decision: dec?.decision ?? (status.result?.phase_1?.domain_mismatch ? "domain_mismatch" : null),
            route: dec?.route ?? null,
            eligibleAmountEur: dec?.eligible_amount_eur ?? null,
            fraudScore: dec?.fraud_score ?? null,
            consistencyStatus: es?.consistency?.status ?? null,
            letterType: status.result?.phase_4?.letter?.letter_type ?? null,
            citationCount: dec?.citations?.length ?? null,
            files: status.files.map((f) => ({
              name: f.filename,
              relativePath: f.relative_path,
              sizeBytes: f.size_bytes,
              kind: f.kind,
            })),
            resultPath: `/results/${encodeURIComponent(jobId)}`,
          });
          timer = setTimeout(() => {
            if (active) {
              router.replace(`/results/${encodeURIComponent(jobId)}`);
            }
          }, 450);
          return;
        }
        if (status.status === "failed") {
          upsertLocalEntry({
            id: `job-${jobId}`,
            jobId,
            status: "failed",
            errorState: status.error_state,
            resultPath: `/waiting/${encodeURIComponent(jobId)}`,
          });
          return;
        }
      } catch (err) {
        if (!active) return;
        setPollError(
          err instanceof Error
            ? err.message
            : "Unable to connect to VeriClaim backend.",
        );
      }

      if (active) {
        timer = setTimeout(poll, 750);
      }
    };

    void poll();
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [jobId, router]);

  const activeIndex = job ? stageToStepIndex(job.current_stage) : 0;
  const isFailed = job?.status === "failed";
  const activeStep = STEPS[Math.min(activeIndex, STEPS.length - 1)];

  return (
    <main className="relative min-h-screen w-full bg-light-background flex flex-col items-center justify-center px-6 py-12 overflow-hidden">
      <AmbientEffects mode="stars" count={18} />

      <div className="relative z-10 w-full max-w-xl flex flex-col items-center gap-8">
        <PartnerHeader variant="compact" animated={false} />

        {isFailed ? (
          <section
            style={{ borderRadius: "15px" }}
            className="w-full border border-red-200 bg-light-surface p-8 flex flex-col items-center text-center gap-5 anim-reveal"
          >
            <div className="w-14 h-14 rounded-full bg-red-50 border border-red-200 flex items-center justify-center text-red-600">
              <span className="material-symbols-outlined text-[28px]">
                error_outline
              </span>
            </div>
            <div className="space-y-1.5">
              <span className="inline-block font-mono text-xs uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-red-50 text-red-700 border border-red-200">
                {job?.error_state || "analysis_failed"}
              </span>
              <h1 className="font-headline text-2xl font-semibold text-light-on-surface">
                Dossier could not be processed
              </h1>
              <p className="text-sm text-light-on-surface-variant max-w-md break-words">
                {job?.error_detail || "An unexpected error interrupted verification."}
              </p>
            </div>
            <Link
              href="/"
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-gradient-to-r from-gradient-start via-gradient-mid to-gradient-end text-light-on-primary text-sm font-medium hover:opacity-95 transition-opacity"
            >
              <span className="material-symbols-outlined text-[18px]">
                arrow_back
              </span>
              Upload another dossier
            </Link>
          </section>
        ) : (
          <section
            aria-label="Analyzing dossier"
            className="w-full flex flex-col items-center gap-6"
          >
            {/* Geometric pulsing AI core inspired by waitingPage_DESIGN.html */}
            <div className="relative w-28 h-28 flex items-center justify-center">
              <svg
                viewBox="0 0 112 112"
                className="w-28 h-28"
                aria-hidden="true"
              >
                <defs>
                  <linearGradient
                    id="blueBlackGrad"
                    x1="0%"
                    y1="0%"
                    x2="100%"
                    y2="100%"
                  >
                    <stop offset="0%" stopColor="#1D4ED8" />
                    <stop offset="55%" stopColor="#002682" />
                    <stop offset="100%" stopColor="#000000" />
                  </linearGradient>
                </defs>
                <g
                  className="anim-orbit"
                  style={{ transformOrigin: "56px 56px" }}
                >
                  <circle
                    cx="56"
                    cy="56"
                    r="46"
                    fill="none"
                    stroke="#E0E1F4"
                    strokeWidth="1.25"
                    strokeDasharray="6 6"
                  />
                  <circle cx="56" cy="10" r="3" fill="#1D4ED8" />
                  <circle cx="102" cy="56" r="2.2" fill="#002682" />
                </g>
                <g
                  className="anim-core-pulse"
                  style={{ transformOrigin: "56px 56px" }}
                >
                  <path
                    d="M56 34 L60.6 51.4 L78 56 L60.6 60.6 L56 78 L51.4 60.6 L34 56 L51.4 51.4 Z"
                    fill="url(#blueBlackGrad)"
                  />
                </g>
              </svg>
            </div>

            {/* Active stage headline */}
            <div className="flex flex-col items-center gap-1.5 text-center">
              <h1
                aria-live="polite"
                className="font-headline text-2xl font-semibold text-light-on-surface"
              >
                {activeIndex >= 4 ? "Finalizing..." : `${activeStep.label}...`}
              </h1>
              <p className="text-sm text-light-on-surface-variant">
                {job?.message || activeStep.subtitle}
              </p>
            </div>

            {/* Linear blue-to-black sweep progress bar */}
            <div
              role="progressbar"
              aria-label="Analyzing dossier"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={job?.progress_pct ?? 10}
              className="w-72 h-1.5 rounded-full bg-light-surface-container overflow-hidden"
            >
              <div className="h-full w-2/5 rounded-full bg-gradient-to-r from-gradient-start via-gradient-mid to-gradient-end animate-sweep" />
            </div>

            {/* Explicit 4-step pipeline tracker */}
            <div
              style={{ borderRadius: "15px" }}
              className="w-full border border-light-outline-variant bg-light-surface p-5 flex flex-col gap-3 mt-2"
            >
              <ol className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {STEPS.map((step, idx) => {
                  const isDone = activeIndex > idx;
                  const isActive = activeIndex === idx;
                  return (
                    <li
                      key={step.key}
                      className={`p-3.5 rounded-xl border transition-all duration-200 flex items-start gap-3 ${
                        isActive
                          ? "border-light-primary-container bg-light-surface-container-low shadow-xs"
                          : isDone
                            ? "border-light-outline-variant bg-light-surface"
                            : "border-light-outline-variant/60 bg-light-surface opacity-60"
                      }`}
                    >
                      <span
                        className={`w-7 h-7 rounded-full flex items-center justify-center shrink-0 text-xs font-mono ${
                          isDone
                            ? "bg-light-primary text-white"
                            : isActive
                              ? "bg-gradient-to-br from-gradient-start via-gradient-mid to-gradient-end text-white"
                              : "bg-light-surface-container text-light-on-surface-variant"
                        }`}
                      >
                        {isDone ? (
                          <span className="material-symbols-outlined text-[16px]">
                            check
                          </span>
                        ) : (
                          idx + 1
                        )}
                      </span>
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-semibold text-light-on-surface">
                            {step.label}
                          </span>
                          {isActive && (
                            <span className="inline-block w-1.5 h-1.5 rounded-full bg-light-primary animate-pulse" />
                          )}
                        </div>
                        <p className="text-xs text-light-on-surface-variant mt-0.5 leading-relaxed">
                          {step.subtitle}
                        </p>
                      </div>
                    </li>
                  );
                })}
              </ol>
            </div>

            {pollError && (
              <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 px-3 py-1.5 rounded-full">
                Reconnecting to backend: {pollError}
              </p>
            )}
          </section>
        )}
      </div>
    </main>
  );
}
