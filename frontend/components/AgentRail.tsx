"use client";

import { Confidence } from "@/lib/useResearch";
import { PIPELINE } from "@/lib/types";

type StageStatus = "pending" | "active" | "done";

function statusFor(index: number, current: number | null, maxStage: number, finished: boolean): StageStatus {
  if (finished) return "done";
  if (current === index) return "active";
  if (index <= maxStage) return "done";
  return "pending";
}

function Check() {
  return (
    <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="3">
      <path d="M5 13l4 4L19 7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function ConfidenceMeter({ c }: { c: Confidence }) {
  const pct = Math.max(0, Math.min(100, c.score));
  const pass = c.score >= c.threshold;
  return (
    <div className="mt-3 rounded-xl border border-white/10 bg-black/30 p-3">
      <div className="mb-1.5 flex items-center justify-between text-[11px] text-zinc-400">
        <span>Critic confidence</span>
        <span>
          review {c.loop}/{c.max}
        </span>
      </div>
      <div className="flex items-center gap-2">
        <div className="relative h-2 flex-1 overflow-hidden rounded-full bg-white/10">
          <div
            className={`h-full rounded-full transition-all duration-700 ${
              pass ? "bg-gradient-to-r from-emerald-400 to-teal-300" : "bg-gradient-to-r from-amber-400 to-orange-300"
            }`}
            style={{ width: `${pct}%` }}
          />
          <div
            className="absolute top-0 h-full w-px bg-white/50"
            style={{ left: `${c.threshold}%` }}
            title={`threshold ${c.threshold}`}
          />
        </div>
        <span className={`w-9 text-right text-sm font-semibold ${pass ? "text-emerald-300" : "text-amber-300"}`}>
          {c.score}
        </span>
      </div>
    </div>
  );
}

export default function AgentRail({
  current,
  maxStage,
  finished,
  confidence,
}: {
  current: number | null;
  maxStage: number;
  finished: boolean;
  confidence: Confidence | null;
}) {
  return (
    <div className="card p-5">
      <h3 className="mb-4 text-xs font-semibold uppercase tracking-widest text-zinc-400">
        Research pipeline
      </h3>
      <ol className="relative space-y-1">
        {PIPELINE.map((a, i) => {
          const st = statusFor(i, current, maxStage, finished);
          return (
            <li key={a.key} className="relative">
              {i < PIPELINE.length - 1 && (
                <span
                  className={`absolute left-[18px] top-9 h-[calc(100%-12px)] w-px ${
                    i < maxStage || finished ? "bg-white/25" : "bg-white/10"
                  }`}
                />
              )}
              <div className="flex items-start gap-3 py-1.5">
                <span
                  className={`relative mt-0.5 flex h-9 w-9 flex-none items-center justify-center rounded-full border text-[11px] font-bold transition-all
                    ${
                      st === "active"
                        ? `${a.accent} ${a.glow} bg-white/5`
                        : st === "done"
                          ? "border-emerald-400/40 bg-emerald-400/10 text-emerald-300"
                          : "border-white/10 bg-white/[0.03] text-zinc-500"
                    }`}
                >
                  {st === "done" ? <Check /> : st === "active" ? <span className={`h-2.5 w-2.5 rounded-full ${a.dot} pulse-ring`} /> : i + 1}
                </span>
                <div className="min-w-0">
                  <div
                    className={`text-sm font-medium ${
                      st === "pending" ? "text-zinc-500" : "text-zinc-100"
                    }`}
                  >
                    {a.label}
                  </div>
                  <div className="text-[11px] text-zinc-500">
                    {st === "active" ? "working…" : a.role}
                  </div>
                </div>
              </div>
              {a.key === "Critic" && confidence && (st === "active" || st === "done" || i <= maxStage) && (
                <ConfidenceMeter c={confidence} />
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
