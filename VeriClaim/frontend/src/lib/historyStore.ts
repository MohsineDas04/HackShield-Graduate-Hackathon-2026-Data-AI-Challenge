export interface StoredFileMeta {
  name: string;
  relativePath: string;
  sizeBytes: number;
  kind: "image" | "pdf" | "text" | "audio" | "json" | "other";
}

export interface DashboardDossierEntry {
  id: string;
  jobId?: string;
  claimId?: string | null;
  folderName: string;
  uploadMode: "folder" | "files" | "sample";
  uploadedAt: string;
  updatedAt: string;
  status: "queued" | "running" | "completed" | "failed";
  files: StoredFileMeta[];
  decision?: string | null;
  route?: string | null;
  eligibleAmountEur?: number | null;
  fraudScore?: number | null;
  consistencyStatus?: string | null;
  letterType?: string | null;
  citationCount?: number | null;
  errorState?: string | null;
  resultPath?: string;
}

const STORAGE_KEY = "vericlaim_dashboard_history_v1";

export function inferFileKind(name: string): StoredFileMeta["kind"] {
  const lower = name.toLowerCase();
  if (/\.(jpg|jpeg|png|svg)$/.test(lower)) return "image";
  if (lower.endsWith(".pdf")) return "pdf";
  if (lower.endsWith(".txt")) return "text";
  if (/\.(mp3|wav|m4a|ogg)$/.test(lower)) return "audio";
  if (lower.endsWith(".json")) return "json";
  return "other";
}

export function loadLocalHistory(): DashboardDossierEntry[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as DashboardDossierEntry[]) : [];
  } catch {
    return [];
  }
}

export function saveLocalHistory(entries: DashboardDossierEntry[]): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(entries.slice(0, 100)));
  } catch {
    // ignore storage quota errors
  }
}

export function upsertLocalEntry(
  entry: Partial<DashboardDossierEntry> & { id: string },
): DashboardDossierEntry[] {
  const list = loadLocalHistory();
  const idx = list.findIndex(
    (item) =>
      item.id === entry.id ||
      (entry.jobId && item.jobId === entry.jobId),
  );
  const now = new Date().toISOString();
  if (idx >= 0) {
    list[idx] = {
      ...list[idx],
      ...entry,
      files: entry.files && entry.files.length > 0 ? entry.files : list[idx].files,
      updatedAt: now,
    };
  } else {
    list.unshift({
      id: entry.id,
      jobId: entry.jobId,
      claimId: entry.claimId ?? null,
      folderName: entry.folderName || "Uploaded Dossier",
      uploadMode: entry.uploadMode || "files",
      uploadedAt: entry.uploadedAt || now,
      updatedAt: now,
      status: entry.status || "queued",
      files: entry.files || [],
      decision: entry.decision ?? null,
      route: entry.route ?? null,
      eligibleAmountEur: entry.eligibleAmountEur ?? null,
      fraudScore: entry.fraudScore ?? null,
      consistencyStatus: entry.consistencyStatus ?? null,
      letterType: entry.letterType ?? null,
      citationCount: entry.citationCount ?? null,
      errorState: entry.errorState ?? null,
      resultPath: entry.resultPath,
    });
  }
  saveLocalHistory(list);
  return list;
}

export function deleteLocalEntry(id: string): DashboardDossierEntry[] {
  const next = loadLocalHistory().filter((item) => item.id !== id);
  saveLocalHistory(next);
  return next;
}

export function clearLocalHistory(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // ignore
  }
}
