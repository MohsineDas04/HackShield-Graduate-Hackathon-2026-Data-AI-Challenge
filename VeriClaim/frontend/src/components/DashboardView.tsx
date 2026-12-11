"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { listSavedRuns } from "@/lib/api";
import {
  clearLocalHistory,
  deleteLocalEntry,
  loadLocalHistory,
  type DashboardDossierEntry,
} from "@/lib/historyStore";
import type { RunBundleSummary } from "@/lib/types";
import { AmbientEffects } from "./AmbientEffects";
import { PartnerHeader } from "./PartnerHeader";

type SourceTab = "all" | "local" | "backend";
type DecisionFilter = "all" | "covered" | "not_covered" | "review" | "failed";

interface UnifiedRow {
  id: string;
  source: "local" | "backend";
  folderName: string;
  claimId: string | null;
  uploadMode: string;
  status: string;
  decision: string | null;
  route: string | null;
  eligibleAmountEur: number | null;
  fraudScore: number | null;
  consistencyStatus: string | null;
  letterType: string | null;
  uploadedAt: string;
  files: DashboardDossierEntry["files"];
  href: string;
}

function formatDate(iso: string): string {
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function badgeStyle(decision: string | null, route: string | null, status: string) {
  if (status === "failed") {
    return { label: "Failed", cls: "bg-red-100 text-red-800 border-red-200" };
  }
  if (status === "queued" || status === "running") {
    return { label: "Analyzing", cls: "bg-blue-100 text-blue-800 border-blue-200" };
  }
  if (decision === "covered") {
    return {
      label: "Covered",
      cls: "bg-emerald-50 text-emerald-800 border-emerald-200",
    };
  }
  if (decision === "not_covered") {
    return { label: "Not Covered", cls: "bg-zinc-900 text-white border-zinc-900" };
  }
  if (route === "fraud_review") {
    return {
      label: "Fraud Review",
      cls: "bg-amber-100 text-amber-900 border-amber-200",
    };
  }
  if (route === "human_review" || decision === "undetermined") {
    return {
      label: "Human Review",
      cls: "bg-light-surface-container text-light-primary border-light-outline-variant",
    };
  }
  return {
    label: status || "Done",
    cls: "bg-light-surface-container-low text-light-on-surface-variant border-light-outline-variant",
  };
}

export function DashboardView() {
  const [localEntries, setLocalEntries] = useState<DashboardDossierEntry[]>([]);
  const [backendRuns, setBackendRuns] = useState<RunBundleSummary[]>([]);
  const [tab, setTab] = useState<SourceTab>("all");
  const [filter, setFilter] = useState<DecisionFilter>("all");
  const [query, setQuery] = useState("");
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const initialLocal = loadLocalHistory();
    Promise.resolve().then(() => {
      if (active) setLocalEntries(initialLocal);
    });
    listSavedRuns()
      .then((runs) => {
        if (active) setBackendRuns(runs);
      })
      .catch(() => {
        // backend offline fallback to localStorage only
      });
    return () => {
      active = false;
    };
  }, []);

  const rows = useMemo<UnifiedRow[]>(() => {
    const localClaimIds = new Set(
      localEntries.map((e) => e.claimId).filter(Boolean) as string[],
    );

    const fromLocal: UnifiedRow[] = localEntries.map((e) => ({
      id: e.id,
      source: "local",
      folderName: e.folderName,
      claimId: e.claimId ?? null,
      uploadMode: e.uploadMode,
      status: e.status,
      decision: e.decision ?? null,
      route: e.route ?? null,
      eligibleAmountEur: e.eligibleAmountEur ?? null,
      fraudScore: e.fraudScore ?? null,
      consistencyStatus: e.consistencyStatus ?? null,
      letterType: e.letterType ?? null,
      uploadedAt: e.updatedAt || e.uploadedAt,
      files: e.files || [],
      href:
        e.resultPath ||
        (e.jobId
          ? e.status === "completed"
            ? `/results/${encodeURIComponent(e.jobId)}`
            : `/waiting/${encodeURIComponent(e.jobId)}`
          : e.claimId
            ? `/results/run/${encodeURIComponent(e.claimId)}`
            : "/"),
    }));

    const fromBackend: UnifiedRow[] = backendRuns
      .filter((r) => tab === "backend" || !localClaimIds.has(r.claim_id))
      .map((r) => ({
        id: `run-${r.claim_id}`,
        source: "backend",
        folderName: r.claim_id,
        claimId: r.claim_id,
        uploadMode: "saved bundle",
        status: "completed",
        decision: r.decision,
        route: r.route,
        eligibleAmountEur: r.eligible_amount_eur,
        fraudScore: r.fraud_score,
        consistencyStatus: r.consistency_status,
        letterType: r.letter_type,
        uploadedAt: r.updated_at,
        files: [],
        href: `/results/run/${encodeURIComponent(r.claim_id)}`,
      }));

    let combined =
      tab === "local"
        ? fromLocal
        : tab === "backend"
          ? fromBackend
          : [...fromLocal, ...fromBackend];

    if (filter !== "all") {
      combined = combined.filter((row) => {
        if (filter === "covered") return row.decision === "covered";
        if (filter === "not_covered") return row.decision === "not_covered";
        if (filter === "review")
          return (
            row.route === "human_review" ||
            row.route === "fraud_review" ||
            row.decision === "undetermined"
          );
        if (filter === "failed") return row.status === "failed";
        return true;
      });
    }

    const q = query.trim().toLowerCase();
    if (q) {
      combined = combined.filter(
        (row) =>
          row.folderName.toLowerCase().includes(q) ||
          (row.claimId || "").toLowerCase().includes(q) ||
          row.files.some((f) => f.name.toLowerCase().includes(q)),
      );
    }

    return combined.sort(
      (a, b) =>
        new Date(b.uploadedAt).getTime() - new Date(a.uploadedAt).getTime(),
    );
  }, [localEntries, backendRuns, tab, filter, query]);

  const stats = useMemo(() => {
    const total = rows.length;
    const covered = rows.filter((r) => r.decision === "covered");
    const review = rows.filter(
      (r) => r.route === "human_review" || r.route === "fraud_review",
    );
    const totalPayout = covered.reduce(
      (acc, r) => acc + (r.eligibleAmountEur ?? 0),
      0,
    );
    const scored = rows.filter((r) => r.fraudScore !== null);
    const avgFraud =
      scored.length > 0
        ? scored.reduce((acc, r) => acc + (r.fraudScore ?? 0), 0) / scored.length
        : 0;
    const totalUploadedFiles = localEntries.reduce(
      (acc, e) => acc + e.files.length,
      0,
    );
    return {
      total,
      coveredCount: covered.length,
      reviewCount: review.length,
      totalPayout,
      avgFraud,
      totalUploadedFiles,
    };
  }, [rows, localEntries]);

  const handleDeleteLocal = (id: string) => {
    setLocalEntries(deleteLocalEntry(id));
  };

  const handleClearLocal = () => {
    clearLocalHistory();
    setLocalEntries([]);
  };

  return (
    <main className="relative min-h-screen w-full bg-light-background pb-16 overflow-x-hidden">
      <AmbientEffects mode="snow" count={16} />

      <header className="sticky top-0 z-30 border-b border-light-outline-variant bg-light-background/90 backdrop-blur-md">
        <div className="max-w-5xl mx-auto px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <PartnerHeader variant="compact" animated={false} />
            <span className="hidden sm:inline-block h-5 w-px bg-light-outline-variant" />
            <span className="font-headline text-sm font-semibold text-light-on-surface">
              Dossier Dashboard
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            {localEntries.length > 0 && (
              <button
                type="button"
                onClick={handleClearLocal}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-light-outline-variant bg-light-surface text-xs font-medium text-light-on-surface-variant hover:bg-red-50 hover:text-red-700 hover:border-red-200 transition-colors cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px]">
                  delete_sweep
                </span>
                Clear local history
              </button>
            )}
            <Link
              href="/"
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-gradient-to-r from-gradient-start via-gradient-mid to-gradient-end text-light-on-primary text-sm font-medium hover:opacity-95 transition-opacity"
            >
              <span className="material-symbols-outlined text-[18px]">
                drive_folder_upload
              </span>
              Upload dossier
            </Link>
          </div>
        </div>
      </header>

      <div className="relative z-10 max-w-5xl mx-auto px-6 pt-8 flex flex-col gap-6">
        {/* KPI Summary Cards */}
        <section
          aria-label="Dashboard summary"
          className="grid grid-cols-2 lg:grid-cols-4 gap-4 anim-reveal"
        >
          <div
            style={{ borderRadius: "15px" }}
            className="border border-light-outline-variant bg-light-surface p-5"
          >
            <div className="text-xs uppercase tracking-wider text-light-on-surface-variant">
              Tracked Dossiers
            </div>
            <div className="font-headline text-2xl font-semibold text-light-on-surface mt-1 tabular-nums">
              {stats.total}
            </div>
            <div className="text-xs text-light-outline mt-1">
              {localEntries.length} in localStorage · {stats.totalUploadedFiles} files shared
            </div>
          </div>

          <div
            style={{ borderRadius: "15px" }}
            className="border border-light-outline-variant bg-light-surface p-5"
          >
            <div className="text-xs uppercase tracking-wider text-light-on-surface-variant">
              Approved Payouts
            </div>
            <div className="font-mono text-2xl font-semibold text-light-primary mt-1 tabular-nums">
              {stats.totalPayout.toFixed(0)} EUR
            </div>
            <div className="text-xs text-light-outline mt-1">
              {stats.coveredCount} covered claim{stats.coveredCount === 1 ? "" : "s"}
            </div>
          </div>

          <div
            style={{ borderRadius: "15px" }}
            className="border border-light-outline-variant bg-light-surface p-5"
          >
            <div className="text-xs uppercase tracking-wider text-light-on-surface-variant">
              Human / Fraud Queue
            </div>
            <div className="font-headline text-2xl font-semibold text-light-on-surface mt-1 tabular-nums">
              {stats.reviewCount}
            </div>
            <div className="text-xs text-light-outline mt-1">
              Pending specialist attention
            </div>
          </div>

          <div
            style={{ borderRadius: "15px" }}
            className="border border-light-outline-variant bg-light-surface p-5"
          >
            <div className="text-xs uppercase tracking-wider text-light-on-surface-variant">
              Avg Fraud Score
            </div>
            <div className="font-mono text-2xl font-semibold text-light-on-surface mt-1 tabular-nums">
              {stats.avgFraud.toFixed(2)}
            </div>
            <div className="text-xs text-light-outline mt-1">
              Normalized risk index [0–1]
            </div>
          </div>
        </section>

        {/* Controls: Source Tabs, Search, Outcome Filters */}
        <section
          style={{ borderRadius: "15px" }}
          className="border border-light-outline-variant bg-light-surface p-4 flex flex-col sm:flex-row flex-wrap items-stretch sm:items-center justify-between gap-3"
        >
          <div className="inline-flex rounded-full border border-light-outline-variant bg-light-surface-container-low p-0.5 text-xs self-start">
            {(
              [
                ["all", "All"],
                ["local", `My Uploads (${localEntries.length})`],
                ["backend", `Saved Runs (${backendRuns.length})`],
              ] as const
            ).map(([val, label]) => (
              <button
                key={val}
                type="button"
                onClick={() => setTab(val)}
                className={`px-3 py-1.5 rounded-full font-medium transition-colors cursor-pointer ${
                  tab === val
                    ? "bg-light-primary text-white"
                    : "text-light-on-surface-variant hover:text-light-on-surface"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter by outcome"
              value={filter}
              onChange={(e) => setFilter(e.target.value as DecisionFilter)}
              className="px-3 py-1.5 rounded-lg border border-light-outline-variant bg-light-surface text-xs text-light-on-surface"
            >
              <option value="all">All outcomes</option>
              <option value="covered">Covered</option>
              <option value="not_covered">Not covered</option>
              <option value="review">Human / Fraud review</option>
              <option value="failed">Failed</option>
            </select>

            <input
              type="search"
              placeholder="Search folder, claim ID, filename..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="px-3 py-1.5 rounded-lg border border-light-outline-variant bg-light-surface text-xs text-light-on-surface w-56"
            />
          </div>
        </section>

        {/* Dossiers List */}
        <section
          aria-label="Uploaded folders and reports"
          style={{ borderRadius: "15px" }}
          className="border border-light-outline-variant bg-light-surface p-6 flex flex-col gap-4"
        >
          <header className="flex items-center justify-between pb-3 border-b border-light-outline-variant">
            <h1 className="text-xs font-medium uppercase tracking-wider text-light-on-surface-variant">
              Shared Folders &amp; Verification Records
            </h1>
            <span className="font-mono text-xs text-light-on-surface-variant tabular-nums">
              {rows.length} record{rows.length === 1 ? "" : "s"}
            </span>
          </header>

          {rows.length === 0 ? (
            <div className="py-12 text-center space-y-3">
              <span className="material-symbols-outlined text-[40px] text-light-outline">
                folder_open
              </span>
              <p className="text-sm text-light-on-surface-variant">
                No uploaded folders match your filter yet. Upload a folder or file batch to see it tracked here.
              </p>
              <Link
                href="/"
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-light-primary text-white text-xs font-medium"
              >
                Upload first dossier
              </Link>
            </div>
          ) : (
            <ul className="divide-y divide-light-outline-variant">
              {rows.map((row) => {
                const badge = badgeStyle(row.decision, row.route, row.status);
                const isExpanded = expandedId === row.id;
                return (
                  <li key={row.id} className="py-4 first:pt-0 last:pb-0 flex flex-col gap-3">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="min-w-0 flex flex-col gap-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="material-symbols-outlined text-[18px] text-light-primary">
                            {row.source === "local" ? "folder" : "inventory_2"}
                          </span>
                          <span className="font-headline text-base font-semibold text-light-on-surface truncate">
                            {row.folderName}
                          </span>
                          {row.claimId && row.claimId !== row.folderName && (
                            <span className="font-mono text-xs px-2 py-0.5 rounded bg-light-surface-container text-light-primary">
                              {row.claimId}
                            </span>
                          )}
                          <span
                            className={`text-[11px] font-medium px-2.5 py-0.5 rounded-full border ${badge.cls}`}
                          >
                            {badge.label}
                          </span>
                          <span className="text-[11px] font-mono text-light-outline">
                            {row.uploadMode}
                          </span>
                        </div>
                        <div className="flex flex-wrap items-center gap-3 text-xs text-light-on-surface-variant">
                          <span>{formatDate(row.uploadedAt)}</span>
                          {row.files.length > 0 && (
                            <span className="font-mono">
                              {row.files.length} file{row.files.length === 1 ? "" : "s"}
                            </span>
                          )}
                          {row.eligibleAmountEur !== null && (
                            <span className="font-mono text-light-on-surface">
                              Payout: {row.eligibleAmountEur.toFixed(2)} EUR
                            </span>
                          )}
                          {row.fraudScore !== null && (
                            <span className="font-mono">
                              Fraud: {row.fraudScore.toFixed(2)}
                            </span>
                          )}
                          {row.consistencyStatus && (
                            <span>Consistency: {row.consistencyStatus}</span>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        {row.files.length > 0 && (
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedId(isExpanded ? null : row.id)
                            }
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-light-outline-variant bg-light-surface text-xs font-medium text-light-on-surface-variant hover:bg-light-surface-container-low cursor-pointer"
                          >
                            <span className="material-symbols-outlined text-[15px]">
                              {isExpanded ? "expand_less" : "attach_file"}
                            </span>
                            Files ({row.files.length})
                          </button>
                        )}
                        <Link
                          href={row.href}
                          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-light-surface-container text-xs font-medium text-light-primary hover:bg-light-primary hover:text-white transition-colors"
                        >
                          Open report
                          <span className="material-symbols-outlined text-[15px]">
                            arrow_forward
                          </span>
                        </Link>
                        {row.source === "local" && (
                          <button
                            type="button"
                            onClick={() => handleDeleteLocal(row.id)}
                            aria-label={`Remove ${row.folderName}`}
                            className="w-8 h-8 inline-flex items-center justify-center rounded-lg border border-light-outline-variant text-light-outline hover:text-red-700 hover:border-red-200 cursor-pointer"
                          >
                            <span className="material-symbols-outlined text-[16px]">
                              delete
                            </span>
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Expanded Shared Files Breakdown */}
                    {isExpanded && row.files.length > 0 && (
                      <div className="rounded-xl border border-light-outline-variant bg-light-surface-container-low/60 p-3.5 grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2">
                        {row.files.map((f) => (
                          <div
                            key={f.relativePath}
                            className="px-3 py-2 rounded-lg bg-white border border-light-outline-variant/80 flex items-center justify-between gap-2 text-xs"
                          >
                            <span className="font-mono text-light-on-surface truncate">
                              {f.name}
                            </span>
                            <span className="font-mono text-[11px] text-light-outline shrink-0">
                              {f.kind.toUpperCase()} · {formatBytes(f.sizeBytes)}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>
    </main>
  );
}
