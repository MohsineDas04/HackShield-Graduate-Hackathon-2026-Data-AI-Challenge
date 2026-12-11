"use client";

import { Suspense } from "react";
import { useParams } from "next/navigation";
import { WaitingView } from "@/components/WaitingView";

function WaitingPageContent() {
  const params = useParams<{ jobId: string }>();
  const jobId = decodeURIComponent(params.jobId || "");
  return <WaitingView jobId={jobId} />;
}

export default function WaitingPage() {
  return (
    <Suspense
      fallback={
        <main className="min-h-screen bg-light-background flex items-center justify-center text-sm text-light-on-surface-variant">
          Initializing analysis view...
        </main>
      }
    >
      <WaitingPageContent />
    </Suspense>
  );
}
