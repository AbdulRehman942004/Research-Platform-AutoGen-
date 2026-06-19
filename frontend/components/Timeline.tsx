"use client";

import { useEffect, useRef } from "react";

import Markdown from "@/components/Markdown";
import { agentLabel, SourceMap } from "@/lib/types";
import { Indicator, TimelineItem } from "@/lib/useResearch";

const ACCENT: Record<string, { ring: string; text: string; bg: string }> = {
  Researcher: { ring: "ring-sky-400/30", text: "text-sky-300", bg: "bg-sky-500/15" },
  Organizer: { ring: "ring-violet-400/30", text: "text-violet-300", bg: "bg-violet-500/15" },
  Critic: { ring: "ring-amber-400/30", text: "text-amber-300", bg: "bg-amber-500/15" },
  ReportGenerator: { ring: "ring-emerald-400/30", text: "text-emerald-300", bg: "bg-emerald-500/15" },
  Admin: { ring: "ring-zinc-400/20", text: "text-zinc-300", bg: "bg-zinc-500/15" },
  Clarifier: { ring: "ring-fuchsia-400/30", text: "text-fuchsia-300", bg: "bg-fuchsia-500/15" },
  You: { ring: "ring-cyan-400/30", text: "text-cyan-200", bg: "bg-cyan-500/15" },
  system: { ring: "ring-zinc-400/20", text: "text-zinc-400", bg: "bg-zinc-500/10" },
};

function accent(agent: string) {
  return ACCENT[agent] ?? ACCENT.system;
}

function Avatar({ agent }: { agent: string }) {
  const a = accent(agent);
  const letter = (agentLabel(agent)[0] ?? "?").toUpperCase();
  return (
    <div
      className={`flex h-9 w-9 flex-none items-center justify-center rounded-xl ${a.bg} ${a.text} text-sm font-bold ring-1 ${a.ring}`}
    >
      {letter}
    </div>
  );
}

function MessageBubble({ item, sources }: { item: TimelineItem; sources: SourceMap }) {
  const isUser = item.agent === "You";
  const a = accent(item.agent);
  return (
    <div className={`flex gap-3 ${isUser ? "flex-row-reverse" : ""}`}>
      <Avatar agent={item.agent} />
      <div className={`min-w-0 max-w-[85%] ${isUser ? "items-end text-right" : ""}`}>
        <div className={`mb-1 text-xs font-semibold ${a.text}`}>{agentLabel(item.agent)}</div>
        <div
          className={`card px-4 py-3 text-left ${
            isUser ? "bg-cyan-500/10 ring-1 ring-cyan-400/20" : ""
          }`}
        >
          <Markdown text={item.content} sources={sources} />
        </div>
      </div>
    </div>
  );
}

function ToolCall({ item }: { item: TimelineItem }) {
  return (
    <div className="ml-12 flex items-center gap-2.5 rounded-xl border border-sky-400/20 bg-sky-400/[0.06] px-3.5 py-2 text-sm">
      <span className="text-sky-300">⚙</span>
      <span className="text-zinc-400">
        <span className={`font-medium text-sky-200`}>{agentLabel(item.agent)}</span> called
      </span>
      <code className="rounded bg-black/30 px-2 py-0.5 font-mono text-[12px] text-sky-200">
        {item.content}
      </code>
    </div>
  );
}

function ToolResult({ item, sources }: { item: TimelineItem; sources: SourceMap }) {
  const lines = item.content.split("\n");
  const head = lines[0];
  const rest = lines.slice(1);
  return (
    <div className="ml-12 rounded-xl border border-emerald-400/20 bg-emerald-400/[0.05] px-3.5 py-2.5 text-sm">
      <div className="flex items-center gap-2 text-emerald-200">
        <span>↳</span>
        <span className="font-medium">{head}</span>
      </div>
      {rest.length > 0 && (
        <ul className="mt-1.5 space-y-0.5 pl-6 text-[13px] text-zinc-400">
          {rest.map((l, i) => {
            const m = l.match(/^(\d+)\.\s*(.*)$/);
            const id = m ? parseInt(m[1], 10) : NaN;
            const title = m ? m[2] : l;
            const ref = sources[id];
            return (
              <li key={i} className="list-disc">
                {ref?.url ? (
                  <a
                    href={ref.url}
                    target="_blank"
                    rel="noopener"
                    className="text-zinc-300 underline decoration-zinc-600 underline-offset-2 transition hover:text-sky-300 hover:decoration-sky-300"
                    title={ref.url}
                  >
                    {title}
                  </a>
                ) : (
                  title
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function Confidence({ item }: { item: TimelineItem }) {
  const [score, threshold, loop, max] = item.content.split("|").map((n) => parseInt(n, 10));
  const pass = score >= threshold;
  return (
    <div className="flex items-center justify-center gap-3 py-1">
      <span className="h-px w-10 bg-white/10" />
      <span
        className={`rounded-full border px-3 py-1 text-xs font-medium ${
          pass
            ? "border-emerald-400/30 bg-emerald-400/10 text-emerald-300"
            : "border-amber-400/30 bg-amber-400/10 text-amber-300"
        }`}
      >
        Critic review {loop}/{max} · confidence {score} {pass ? "≥" : "<"} {threshold}
        {pass ? " — approved" : " — revising"}
      </span>
      <span className="h-px w-10 bg-white/10" />
    </div>
  );
}

function Notice({ item, tone }: { item: TimelineItem; tone: "info" | "error" | "warn" | "ok" }) {
  const styles = {
    info: "text-zinc-400",
    error: "border-rose-400/30 bg-rose-500/10 text-rose-300",
    warn: "border-amber-400/30 bg-amber-500/10 text-amber-300",
    ok: "border-emerald-400/30 bg-emerald-500/10 text-emerald-300",
  };
  if (tone === "info") {
    return <div className="text-center text-xs text-zinc-500">{item.content}</div>;
  }
  return (
    <div className={`mx-auto w-fit rounded-full border px-4 py-1.5 text-xs font-medium ${styles[tone]}`}>
      {item.content}
    </div>
  );
}

function ThinkingIndicator({ indicator }: { indicator: Indicator }) {
  const a = accent(indicator.agent);
  return (
    <div className="flex gap-3">
      <Avatar agent={indicator.agent} />
      <div className="card flex items-center gap-3 px-4 py-3">
        {indicator.kind === "tool" ? (
          <>
            <span className="h-4 w-4 rounded-full border-2 border-white/15 border-t-sky-300 spin" />
            <span className="text-sm text-zinc-400">
              Running <span className="font-mono text-sky-200">{indicator.tool}</span>…
            </span>
          </>
        ) : (
          <>
            <span className={`dot-bounce flex items-center gap-1 ${a.text}`}>
              <span /> <span /> <span />
            </span>
            <span className="text-sm text-zinc-400">{agentLabel(indicator.agent)} is thinking…</span>
          </>
        )}
      </div>
    </div>
  );
}

export default function Timeline({
  items,
  indicator,
  sources,
}: {
  items: TimelineItem[];
  indicator: Indicator | null;
  sources: SourceMap;
}) {
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [items, indicator]);

  return (
    <div className="space-y-4">
      {items.map((item) => (
        <div key={item.id} className="fadeup">
          {item.type === "message" && <MessageBubble item={item} sources={sources} />}
          {item.type === "tool_call" && <ToolCall item={item} />}
          {item.type === "tool_result" && <ToolResult item={item} sources={sources} />}
          {item.type === "confidence" && <Confidence item={item} />}
          {item.type === "status" && <Notice item={item} tone="info" />}
          {item.type === "done" && <Notice item={item} tone="ok" />}
          {item.type === "cancelled" && <Notice item={item} tone="warn" />}
          {item.type === "error" && <Notice item={item} tone="error" />}
        </div>
      ))}
      {indicator && (
        <div className="fadeup">
          <ThinkingIndicator indicator={indicator} />
        </div>
      )}
      <div ref={endRef} />
    </div>
  );
}
