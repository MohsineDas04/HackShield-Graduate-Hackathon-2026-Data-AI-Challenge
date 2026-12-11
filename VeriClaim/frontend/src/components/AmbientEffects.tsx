"use client";

import { useEffect, useMemo, useRef } from "react";

interface AmbientEffectsProps {
  mode: "snow" | "stars";
  count?: number;
}

const COLORS = ["#0037B0", "#1D4ED8", "#3B1F11", "#4A2817"];

export function AmbientEffects({ mode, count = 24 }: AmbientEffectsProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const particles = useMemo(() => {
    return Array.from({ length: count }, (_, i) => {
      if (mode === "snow") {
        return {
          id: i,
          size: `${(2 + (i % 3) * 0.75).toFixed(2)}px`,
          left: `${((i * 37 + 11) % 96) + 2}%`,
          top: "-12px",
          duration: `${(7.5 + (i % 5) * 1.4).toFixed(1)}s`,
          delay: `${(1.2 + (i % 7) * 0.75).toFixed(2)}s`,
          driftX: `${(i % 2 === 0 ? 1 : -1) * (4 + (i % 4) * 3)}px`,
          driftY: "0px",
          opacity: (0.42 + (i % 3) * 0.12).toFixed(2),
          color: COLORS[i % COLORS.length],
        };
      }
      return {
        id: i,
        size: `${8 + (i % 4) * 3}px`,
        top: `${((i * 29 + 8) % 86) + 7}%`,
        left: `${((i * 43 + 6) % 90) + 5}%`,
        duration: `${(3.4 + (i % 5) * 0.8).toFixed(1)}s`,
        delay: `${((i * 0.38) % 3.2).toFixed(2)}s`,
        driftX: `${(i % 2 === 0 ? 1 : -1) * (22 + (i % 5) * 12)}px`,
        driftY: `${(i % 3 === 0 ? -1 : 1) * (16 + (i % 4) * 10)}px`,
        opacity: (0.55 + (i % 3) * 0.14).toFixed(2),
        color: COLORS[i % COLORS.length],
      };
    });
  }, [mode, count]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const points: Array<{ x: number; y: number; t: number }> = [];
    const maxAge = 550;
    let rafId: number | null = null;

    const resize = () => {
      const dpr = window.devicePixelRatio || 1;
      canvas.width = window.innerWidth * dpr;
      canvas.height = window.innerHeight * dpr;
      canvas.style.width = `${window.innerWidth}px`;
      canvas.style.height = `${window.innerHeight}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const drawStrand = (
      now: number,
      rgb: string,
      baseWidth: number,
      offset: number,
    ) => {
      if (points.length < 2) return;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      for (let i = 1; i < points.length; i++) {
        const p0 = points[i - 1];
        const p1 = points[i];
        const life = Math.max(0, 1 - (now - p1.t) / maxAge);
        if (life <= 0) continue;
        ctx.beginPath();
        ctx.moveTo(p0.x + offset, p0.y + offset);
        if (i < points.length - 1) {
          const p2 = points[i + 1];
          ctx.quadraticCurveTo(
            p1.x + offset,
            p1.y + offset,
            (p1.x + p2.x) * 0.5 + offset,
            (p1.y + p2.y) * 0.5 + offset,
          );
        } else {
          ctx.lineTo(p1.x + offset, p1.y + offset);
        }
        ctx.strokeStyle = `rgba(${rgb}, ${(life * 0.68).toFixed(3)})`;
        ctx.lineWidth = Math.max(0.35, life * baseWidth);
        ctx.stroke();
      }
    };

    const render = (now: number) => {
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
      while (points.length > 0 && now - points[0].t > maxAge) {
        points.shift();
      }
      if (points.length > 1) {
        drawStrand(now, "59, 31, 17", 1.7, 0);
        drawStrand(now, "29, 78, 216", 1.35, 2.2);
      }
      if (points.length > 0) {
        rafId = window.requestAnimationFrame(render);
      } else {
        rafId = null;
      }
    };

    const onMove = (e: MouseEvent) => {
      const now = performance.now();
      const last = points[points.length - 1];
      if (last) {
        points.push({
          x: last.x + (e.clientX - last.x) * 0.65,
          y: last.y + (e.clientY - last.y) * 0.65,
          t: now,
        });
      }
      points.push({ x: e.clientX, y: e.clientY, t: now });
      if (points.length > 48) points.shift();
      if (!rafId) rafId = window.requestAnimationFrame(render);
    };

    resize();
    window.addEventListener("resize", resize);
    window.addEventListener("mousemove", onMove, { passive: true });
    return () => {
      window.removeEventListener("resize", resize);
      window.removeEventListener("mousemove", onMove);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, []);

  return (
    <>
      <div
        className="fixed inset-0 pointer-events-none overflow-hidden z-0"
        aria-hidden="true"
      >
        {particles.map((p) =>
          mode === "snow" ? (
            <span
              key={p.id}
              className="snow-dot"
              style={
                {
                  width: p.size,
                  height: p.size,
                  left: p.left,
                  backgroundColor: p.color,
                  "--fall-duration": p.duration,
                  "--fall-delay": p.delay,
                  "--drift-x": p.driftX,
                  "--snow-opacity": p.opacity,
                } as React.CSSProperties
              }
            />
          ) : (
            <span
              key={p.id}
              className="floating-star"
              style={
                {
                  top: p.top,
                  left: p.left,
                  width: p.size,
                  height: p.size,
                  "--dx": p.driftX,
                  "--dy": p.driftY,
                  "--star-duration": p.duration,
                  "--star-delay": p.delay,
                  "--star-opacity": p.opacity,
                } as React.CSSProperties
              }
            >
              <svg viewBox="0 0 24 24" className="w-full h-full">
                <path
                  d="M12 1 L14.6 9.4 L23 12 L14.6 14.6 L12 23 L9.4 14.6 L1 12 L9.4 9.4 Z"
                  fill={p.color}
                />
              </svg>
            </span>
          ),
        )}
      </div>
      <canvas
        ref={canvasRef}
        className="fixed inset-0 pointer-events-none z-50"
        aria-hidden="true"
      />
    </>
  );
}
