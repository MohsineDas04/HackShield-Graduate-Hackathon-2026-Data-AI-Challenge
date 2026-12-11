"use client";

import Link from "next/link";

interface PartnerHeaderProps {
  variant?: "hero" | "compact";
  animated?: boolean;
}

export function PartnerHeader({
  variant = "hero",
  animated = true,
}: PartnerHeaderProps) {
  if (variant === "compact") {
    return (
      <Link
        href="/"
        className="inline-flex items-center gap-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-light-primary-container rounded-md px-1"
        aria-label="VeriClaim Home"
      >
        <img
          src="/brand/axa-logo.svg"
          alt="AXA"
          className="h-7 w-auto axa-mark"
        />
        <img
          src="/brand/x-shape.png"
          alt=""
          aria-hidden="true"
          className="h-3.5 w-auto opacity-80"
        />
        <img
          src="/brand/team-logo.png"
          alt="VeriClaim"
          className="h-7 w-auto"
        />
      </Link>
    );
  }

  return (
    <header
      className="flex items-center justify-center gap-6 sm:gap-8"
      aria-label="Partner marks"
    >
      <img
        src="/brand/axa-logo.svg"
        alt="AXA"
        className={`h-11 sm:h-12 w-auto axa-mark ${animated ? "anim-from-left" : ""}`}
      />
      <img
        src="/brand/x-shape.png"
        alt=""
        aria-hidden="true"
        className={`h-6 sm:h-7 w-auto opacity-80 ${animated ? "anim-from-top" : ""}`}
      />
      <img
        src="/brand/team-logo.png"
        alt="VeriClaim"
        className={`h-11 sm:h-12 w-auto ${animated ? "anim-from-right" : ""}`}
      />
    </header>
  );
}
