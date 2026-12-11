"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  analyzeSampleDossier,
  listSampleDossiers,
  listSavedRuns,
  uploadDossierFiles,
} from "@/lib/api";
import { inferFileKind, upsertLocalEntry } from "@/lib/historyStore";
import type { DossierSampleInfo, RunBundleSummary } from "@/lib/types";
import { AmbientEffects } from "./AmbientEffects";
import { PartnerHeader } from "./PartnerHeader";

type UploadMode = "folder" | "files";

interface StagedFile {
  id: string;
  file: File;
  relativePath: string;
}

interface FsEntry {
  isFile: boolean;
  isDirectory: boolean;
  name: string;
  file?: (cb: (file: File) => void, err?: (e: unknown) => void) => void;
  createReader?: () => {
    readEntries: (
      cb: (entries: FsEntry[]) => void,
      err?: (e: unknown) => void,
    ) => void;
  };
}

async function readDirectoryEntry(
  entry: FsEntry,
  prefix = "",
): Promise<Array<{ file: File; relativePath: string }>> {
  if (entry.isFile && entry.file) {
    return new Promise((resolve, reject) => {
      entry.file!(
        (file) =>
          resolve([
            {
              file,
              relativePath: prefix ? `${prefix}/${file.name}` : file.name,
            },
          ]),
        reject,
      );
    });
  }
  if (entry.isDirectory && entry.createReader) {
    const reader = entry.createReader();
    const collected: FsEntry[] = [];
    await new Promise<void>((resolve, reject) => {
      const readBatch = () => {
        reader.readEntries((entries) => {
          if (entries.length === 0) {
            resolve();
          } else {
            collected.push(...entries);
            readBatch();
          }
        }, reject);
      };
      readBatch();
    });
    const nextPrefix = prefix ? `${prefix}/${entry.name}` : entry.name;
    const nested = await Promise.all(
      collected.map((child) => readDirectoryEntry(child, nextPrefix)),
    );
    return nested.flat();
  }
  return [];
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function fileBadge(filename: string): { label: string; icon: string } {
  const lower = filename.toLowerCase();
  if (lower.endsWith(".json")) return { label: "JSON", icon: "data_object" };
  if (/\.(jpg|jpeg|png|svg)$/.test(lower))
    return { label: "IMAGE", icon: "image" };
  if (lower.endsWith(".pdf") || lower.endsWith(".txt"))
    return { label: "DOC", icon: "description" };
  if (/\.(mp3|wav|m4a|ogg)$/.test(lower))
    return { label: "AUDIO", icon: "graphic_eq" };
  return { label: "FILE", icon: "draft" };
}

export function UploadWorkspace() {
  const router = useRouter();
  const folderInputRef = useRef<HTMLInputElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [mode, setMode] = useState<UploadMode>("folder");
  const [stagedFiles, setStagedFiles] = useState<StagedFile[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [samples, setSamples] = useState<DossierSampleInfo[]>([]);
  const [recentRuns, setRecentRuns] = useState<RunBundleSummary[]>([]);
  const [showDrawer, setShowDrawer] = useState<"none" | "samples" | "runs">(
    "none",
  );

  useEffect(() => {
    let active = true;
    Promise.allSettled([listSampleDossiers(), listSavedRuns()]).then(
      ([sRes, rRes]) => {
        if (!active) return;
        if (sRes.status === "fulfilled") setSamples(sRes.value);
        if (rRes.status === "fulfilled") setRecentRuns(rRes.value);
      },
    );
    return () => {
      active = false;
    };
  }, []);

  const submitEntries = useCallback(
    async (
      entries: Array<{ file: File; relativePath: string }>,
      uploadMode: "folder" | "files",
    ) => {
      if (entries.length === 0) return;
      setSubmitting(true);
      setError(null);
      try {
        const job = await uploadDossierFiles(entries);
        const firstPath = entries[0]?.relativePath || "";
        const folderName =
          firstPath.includes("/") && uploadMode === "folder"
            ? firstPath.split("/")[0]
            : `Upload (${entries.length} file${entries.length === 1 ? "" : "s"})`;
        upsertLocalEntry({
          id: `job-${job.job_id}`,
          jobId: job.job_id,
          folderName,
          uploadMode,
          status: job.status,
          files: entries.map((e) => ({
            name: e.file.name,
            relativePath: e.relativePath,
            sizeBytes: e.file.size,
            kind: inferFileKind(e.file.name),
          })),
          resultPath: `/waiting/${encodeURIComponent(job.job_id)}`,
        });
        router.push(`/waiting/${encodeURIComponent(job.job_id)}`);
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Could not reach VeriClaim API. Make sure FastAPI is running on port 8000.",
        );
        setSubmitting(false);
      }
    },
    [router],
  );

  const appendStagedFiles = useCallback(
    (incoming: Array<{ file: File; relativePath: string }>) => {
      setError(null);
      setStagedFiles((prev) => {
        const map = new Map<string, StagedFile>();
        for (const item of prev) map.set(item.relativePath, item);
        for (const entry of incoming) {
          map.set(entry.relativePath, {
            id: `${entry.relativePath}-${entry.file.size}-${entry.file.lastModified}`,
            file: entry.file,
            relativePath: entry.relativePath,
          });
        }
        return Array.from(map.values());
      });
    },
    [],
  );

  const handleFolderSelected = (e: React.ChangeEvent<HTMLInputElement>) => {
    const fileList = e.target.files;
    if (!fileList || fileList.length === 0) return;
    const entries = Array.from(fileList).map((file) => {
      const rel =
        (file as File & { webkitRelativePath?: string }).webkitRelativePath ||
        file.name;
      return { file, relativePath: rel };
    });
    e.target.value = "";
    // Full folder upload immediately moves straight to the waiting page
    void submitEntries(entries, "folder");
  };

  const handleFilesSelected = (e: React.ChangeEvent<HTMLInputElement>) => {
    const fileList = e.target.files;
    if (!fileList || fileList.length === 0) return;
    const entries = Array.from(fileList).map((file) => ({
      file,
      relativePath: file.name,
    }));
    e.target.value = "";
    setMode("files");
    appendStagedFiles(entries);
  };

  const handleDrop = async (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    if (submitting) return;

    const items = e.dataTransfer?.items;
    if (items && items.length > 0) {
      const rawEntries: FsEntry[] = [];
      let hasDirectory = false;
      for (let i = 0; i < items.length; i++) {
        const item = items[i] as DataTransferItem & {
          webkitGetAsEntry?: () => FsEntry | null;
        };
        const fsEntry = item.webkitGetAsEntry?.();
        if (fsEntry) {
          if (fsEntry.isDirectory) hasDirectory = true;
          rawEntries.push(fsEntry);
        }
      }

      if (rawEntries.length > 0) {
        const nested = await Promise.all(
          rawEntries.map((ent) => readDirectoryEntry(ent)),
        );
        const flat = nested.flat();
        if (flat.length === 0) return;
        if (hasDirectory) {
          // Dropped a full folder -> immediately move to waiting
          void submitEntries(flat, "folder");
        } else {
          // Dropped individual file(s) -> show staged files + Add more + Submit
          setMode("files");
          appendStagedFiles(flat);
        }
        return;
      }
    }

    const fallbackFiles = e.dataTransfer?.files;
    if (fallbackFiles && fallbackFiles.length > 0) {
      setMode("files");
      appendStagedFiles(
        Array.from(fallbackFiles).map((file) => ({
          file,
          relativePath: file.name,
        })),
      );
    }
  };

  const handleRunSample = async (sample: DossierSampleInfo) => {
    setSubmitting(true);
    setError(null);
    try {
      const job = await analyzeSampleDossier(sample.dossier_path);
      upsertLocalEntry({
        id: `job-${job.job_id}`,
        jobId: job.job_id,
        claimId: sample.claim_id,
        folderName: sample.name,
        uploadMode: "sample",
        status: job.status,
        files: job.files.map((f) => ({
          name: f.filename,
          relativePath: f.relative_path,
          sizeBytes: f.size_bytes,
          kind: f.kind,
        })),
        resultPath: `/waiting/${encodeURIComponent(job.job_id)}`,
      });
      router.push(`/waiting/${encodeURIComponent(job.job_id)}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start sample run");
      setSubmitting(false);
    }
  };

  const removeStaged = (relativePath: string) => {
    setStagedFiles((prev) =>
      prev.filter((item) => item.relativePath !== relativePath),
    );
  };

  const hasClaimJson = stagedFiles.some(
    (f) => f.file.name.toLowerCase() === "claim.json",
  );

  const featuredSamples = samples
    .filter((s) => s.phase === "phase_4" || s.phase === "phase_3")
    .slice(0, 12);

  return (
    <main className="relative min-h-screen w-full bg-light-background flex flex-col items-center justify-center px-6 py-12 overflow-hidden">
      <AmbientEffects mode="snow" count={26} />

      <div className="relative z-10 w-full max-w-2xl flex flex-col items-center gap-8">
        <PartnerHeader variant="hero" animated />

        <section
          aria-label="Upload claim dossier"
          className="anim-wake-up w-full flex flex-col items-center gap-4"
        >
          {/* Mode selector pills: Full Folder vs File by File */}
          <div
            role="tablist"
            aria-label="Upload mode"
            className="inline-flex items-center p-1 rounded-full border border-light-outline-variant bg-light-surface-container-low"
          >
            <button
              type="button"
              role="tab"
              aria-selected={mode === "folder"}
              disabled={submitting}
              onClick={() => {
                setMode("folder");
                setError(null);
              }}
              className={`inline-flex items-center gap-2 px-4 py-1.5 rounded-full text-sm font-medium transition-all duration-150 cursor-pointer ${
                mode === "folder"
                  ? "bg-gradient-to-r from-gradient-start via-gradient-mid to-gradient-end text-light-on-primary shadow-sm"
                  : "text-light-on-surface-variant hover:text-light-on-surface"
              }`}
            >
              <span className="material-symbols-outlined text-[18px]">
                drive_folder_upload
              </span>
              Full folder
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "files"}
              disabled={submitting}
              onClick={() => {
                setMode("files");
                setError(null);
              }}
              className={`inline-flex items-center gap-2 px-4 py-1.5 rounded-full text-sm font-medium transition-all duration-150 cursor-pointer ${
                mode === "files"
                  ? "bg-gradient-to-r from-gradient-start via-gradient-mid to-gradient-end text-light-on-primary shadow-sm"
                  : "text-light-on-surface-variant hover:text-light-on-surface"
              }`}
            >
              <span className="material-symbols-outlined text-[18px]">
                upload_file
              </span>
              File by file
              {stagedFiles.length > 0 && (
                <span className="ml-0.5 px-1.5 py-0.2 rounded-full text-xs font-mono bg-white/20">
                  {stagedFiles.length}
                </span>
              )}
            </button>
          </div>

          {/* Primary Dropzone Card matching openPage_DESIGN.html */}
          <div
            role="button"
            tabIndex={0}
            aria-label={
              mode === "folder"
                ? "Upload full dossier folder"
                : "Upload files one by one"
            }
            onClick={() => {
              if (submitting) return;
              if (mode === "folder") {
                folderInputRef.current?.click();
              } else {
                fileInputRef.current?.click();
              }
            }}
            onKeyDown={(e) => {
              if (submitting) return;
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                if (mode === "folder") folderInputRef.current?.click();
                else fileInputRef.current?.click();
              }
            }}
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
            style={{ borderRadius: "15px" }}
            className={`w-full min-h-[260px] border border-dashed p-8 flex flex-col items-center justify-center text-center cursor-pointer transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-light-primary-container focus-visible:ring-offset-2 ${
              isDragging
                ? "bg-light-surface-container-low border-light-primary-container"
                : "bg-light-surface border-light-outline hover:bg-light-surface-container-low hover:border-light-primary-container"
            }`}
          >
            <div className="w-16 h-16 rounded-full bg-gradient-to-br from-gradient-start via-gradient-mid to-gradient-end flex items-center justify-center text-light-on-primary mb-6 shadow-sm">
              <span
                className="material-symbols-outlined text-[32px]"
                aria-hidden="true"
              >
                {submitting
                  ? "hourglass_top"
                  : mode === "folder"
                    ? "drive_folder_upload"
                    : "note_add"}
              </span>
            </div>

            <h1 className="font-headline text-2xl font-semibold tracking-tight text-light-on-surface mb-2">
              {submitting
                ? "Uploading dossier..."
                : mode === "folder"
                  ? "Upload folder"
                  : stagedFiles.length === 0
                    ? "Upload files"
                    : "Drop or add more files"}
            </h1>

            <p className="text-base text-light-on-surface-variant max-w-md text-pretty">
              {mode === "folder"
                ? "Select or drop a complete claim folder — analysis starts immediately"
                : "Add claim.json, damage photos, repair PDFs, or audio clips one by one, then submit"}
            </p>

            {/* Hidden inputs */}
            <input
              ref={folderInputRef}
              type="file"
              webkitdirectory=""
              multiple
              onChange={handleFolderSelected}
              className="sr-only"
              aria-label="Select claim dossier folder"
            />
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".json,.jpg,.jpeg,.png,.svg,.pdf,.txt,.mp3,.wav,.m4a,.ogg"
              onChange={handleFilesSelected}
              className="sr-only"
              aria-label="Select claim files"
            />
          </div>

          {/* File-by-file Staging Tray (Add more + Submit) */}
          {mode === "files" && stagedFiles.length > 0 && (
            <div
              style={{ borderRadius: "15px" }}
              className="w-full border border-light-outline-variant bg-light-surface p-5 flex flex-col gap-4 anim-reveal"
            >
              <div className="flex items-center justify-between gap-2 pb-3 border-b border-light-outline-variant">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-medium uppercase tracking-wider text-light-on-surface-variant">
                    Selected files
                  </span>
                  <span className="font-mono text-xs px-2 py-0.5 rounded-full bg-light-surface-container text-light-primary">
                    {stagedFiles.length}
                  </span>
                </div>
                {!hasClaimJson && (
                  <span className="text-xs text-amber-700 bg-amber-50 border border-amber-200 px-2.5 py-0.5 rounded-full">
                    Add claim.json before submitting
                  </span>
                )}
              </div>

              <ul className="divide-y divide-light-outline-variant max-h-56 overflow-y-auto">
                {stagedFiles.map((item) => {
                  const badge = fileBadge(item.file.name);
                  return (
                    <li
                      key={item.id}
                      className="py-2.5 flex items-center justify-between gap-3 text-sm"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <span className="material-symbols-outlined text-[18px] text-light-primary shrink-0">
                          {badge.icon}
                        </span>
                        <span className="font-mono text-[13px] text-light-on-surface truncate">
                          {item.relativePath}
                        </span>
                        <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-light-surface-container-low text-light-on-surface-variant shrink-0">
                          {badge.label}
                        </span>
                      </div>
                      <div className="flex items-center gap-3 shrink-0">
                        <span className="font-mono text-xs text-light-outline tabular-nums">
                          {formatBytes(item.file.size)}
                        </span>
                        <button
                          type="button"
                          onClick={() => removeStaged(item.relativePath)}
                          aria-label={`Remove ${item.file.name}`}
                          className="w-7 h-7 inline-flex items-center justify-center rounded border border-light-outline-variant text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface cursor-pointer"
                        >
                          <span className="material-symbols-outlined text-[16px]">
                            close
                          </span>
                        </button>
                      </div>
                    </li>
                  );
                })}
              </ul>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => fileInputRef.current?.click()}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-light-outline-variant bg-light-surface text-sm font-medium text-light-on-surface hover:bg-light-surface-container-low transition-colors cursor-pointer"
                >
                  <span className="material-symbols-outlined text-[18px] text-light-primary">
                    add
                  </span>
                  Add more files
                </button>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => setStagedFiles([])}
                    className="px-3 py-2 text-sm text-light-on-surface-variant hover:text-light-on-surface cursor-pointer"
                  >
                    Clear
                  </button>
                  <button
                    type="button"
                    disabled={submitting || stagedFiles.length === 0}
                    onClick={() =>
                      void submitEntries(
                        stagedFiles.map((s) => ({
                          file: s.file,
                          relativePath: s.relativePath,
                        })),
                        "files",
                      )
                    }
                    className="inline-flex items-center gap-2 px-5 py-2 rounded-lg bg-gradient-to-r from-gradient-start via-gradient-mid to-gradient-end text-light-on-primary text-sm font-medium hover:opacity-95 disabled:opacity-50 transition-opacity cursor-pointer"
                  >
                    <span className="material-symbols-outlined text-[18px]">
                      arrow_forward
                    </span>
                    {submitting ? "Submitting..." : "Submit & Analyze"}
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Error Banner */}
          {error && (
            <div
              role="alert"
              style={{ borderRadius: "12px" }}
              className="w-full border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 flex items-start gap-2.5"
            >
              <span className="material-symbols-outlined text-[18px] text-red-600 mt-0.5">
                error
              </span>
              <span className="break-words">{error}</span>
            </div>
          )}

          {/* Quick Access Bar: Dashboard, Sample Dossiers & Recent Reports */}
          <div className="w-full pt-2 flex flex-col items-center gap-3">
            <div className="flex flex-wrap items-center justify-center gap-2">
              <Link
                href="/dashboard"
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full border border-light-primary-container/40 bg-light-surface-container-low text-xs font-medium text-light-primary hover:bg-light-primary hover:text-white transition-colors"
              >
                <span className="material-symbols-outlined text-[16px]">
                  dashboard
                </span>
                Open dashboard
              </Link>
              {featuredSamples.length > 0 && (
                  <button
                    type="button"
                    onClick={() =>
                      setShowDrawer((cur) =>
                        cur === "samples" ? "none" : "samples",
                      )
                    }
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full border border-light-outline-variant bg-light-surface text-xs font-medium text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface transition-colors cursor-pointer"
                  >
                    <span className="material-symbols-outlined text-[16px] text-light-primary">
                      science
                    </span>
                    Try sample dossier ({featuredSamples.length})
                  </button>
                )}
                {recentRuns.length > 0 && (
                  <button
                    type="button"
                    onClick={() =>
                      setShowDrawer((cur) => (cur === "runs" ? "none" : "runs"))
                    }
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full border border-light-outline-variant bg-light-surface text-xs font-medium text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface transition-colors cursor-pointer"
                  >
                    <span className="material-symbols-outlined text-[16px] text-light-primary">
                      history
                    </span>
                    Recent results ({recentRuns.length})
                  </button>
                )}
              </div>

              {showDrawer === "samples" && (
                <div
                  style={{ borderRadius: "15px" }}
                  className="w-full border border-light-outline-variant bg-light-surface p-4 grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-h-64 overflow-y-auto anim-reveal"
                >
                  {featuredSamples.map((s) => (
                    <button
                      key={s.dossier_path}
                      type="button"
                      disabled={submitting}
                      onClick={() => void handleRunSample(s)}
                      className="text-left p-3 rounded-lg border border-light-outline-variant hover:border-light-primary-container hover:bg-light-surface-container-low transition-colors flex flex-col gap-1 cursor-pointer"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-xs text-light-primary font-medium">
                          {s.claim_id || s.phase}
                        </span>
                        <span className="text-[11px] text-light-outline">
                          {s.image_count} img{s.has_pdf ? " · doc" : ""}
                          {s.has_audio ? " · audio" : ""}
                        </span>
                      </div>
                      <span className="text-xs font-medium text-light-on-surface truncate">
                        {s.name.replace(/^p[34]_\d+_/, "").replaceAll("_", " ")}
                      </span>
                    </button>
                  ))}
                </div>
              )}

              {showDrawer === "runs" && (
                <div
                  style={{ borderRadius: "15px" }}
                  className="w-full border border-light-outline-variant bg-light-surface p-4 grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-h-64 overflow-y-auto anim-reveal"
                >
                  {recentRuns.slice(0, 12).map((run) => (
                    <Link
                      key={run.claim_id}
                      href={`/results/run/${encodeURIComponent(run.claim_id)}`}
                      className="p-3 rounded-lg border border-light-outline-variant hover:border-light-primary-container hover:bg-light-surface-container-low transition-colors flex items-center justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <div className="font-mono text-xs font-medium text-light-primary">
                          {run.claim_id}
                        </div>
                        <div className="text-xs text-light-on-surface-variant capitalize">
                          {run.decision.replace("_", " ")} ·{" "}
                          {run.route.replace("_", " ")}
                        </div>
                      </div>
                      <span className="font-mono text-xs text-light-on-surface shrink-0">
                        {(run.eligible_amount_eur ?? 0).toFixed(0)} EUR
                      </span>
                    </Link>
                  ))}
                </div>
              )}
            </div>
        </section>
      </div>
    </main>
  );
}
