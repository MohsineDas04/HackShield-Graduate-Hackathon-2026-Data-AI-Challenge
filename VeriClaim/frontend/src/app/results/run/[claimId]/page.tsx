"use client";

import { Suspense } from "react";
import { useParams } from "next/navigation";
import { ResultsView } from "@/components/ResultsView";

function RunResultsContent() {
  const params = useParams<{ claimId: string }>();
  const claimId = decodeURIComponent(params.claimId || "");
  return <ResultsView mode="run" identifier={claimId} />;
}

export default function RunResultsPage() {
  return (
    <Suspense
      fallback={
        <main className="min-h-screen bg-light-background flex items-center justify-center text-sm text-light-on-surface-variant">
          Loading verification report...
        </main>
      }
    >
      <RunResultsContent />
    </Suspense>
  );
}
