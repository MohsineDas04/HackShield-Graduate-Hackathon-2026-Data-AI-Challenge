"use client";

import { Suspense } from "react";
import { useParams } from "next/navigation";
import { ResultsView } from "@/components/ResultsView";

function JobResultsContent() {
  const params = useParams<{ jobId: string }>();
  const jobId = decodeURIComponent(params.jobId || "");
  return <ResultsView mode="job" identifier={jobId} />;
}

export default function JobResultsPage() {
  return (
    <Suspense
      fallback={
        <main className="min-h-screen bg-light-background flex items-center justify-center text-sm text-light-on-surface-variant">
          Loading verification report...
        </main>
      }
    >
      <JobResultsContent />
    </Suspense>
  );
}
