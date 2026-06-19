"use client";

import { useState } from "react";

import AgentRail from "@/components/AgentRail";
import Timeline from "@/components/Timeline";
import { reportUrl } from "@/lib/api";
import { PIPELINE } from "@/lib/types";
import { useResearch } from "@/lib/useResearch";

const EXAMPLES = [
  "What are the leading solid-state battery approaches targeting EVs in 2025?",
  "How does retrieval-augmented generation improve large language models?",
  "What is the current state of nuclear fusion energy research?",
];

const STATUS_LABEL: Record<string, { text: string; cls: string }> = {
  idle: { text: "Ready", cls: "bg-white/10 text-zinc-300" },
  reviewing: { text: "Reviewing question", cls: "bg-amber-400/15 text-amber-300" },
  awaiting_input: { text: "Needs your input", cls: "bg-fuchsia-400/15 text-fuchsia-300" },
  running: { text: "Researching", cls: "bg-sky-400/15 text-sky-300" },
  done: { text: "Complete", cls: "bg-emerald-400/15 text-emerald-300" },
  cancelled: { text: "Cancelled", cls: "bg-amber-400/15 text-amber-300" },
  error: { text: "Error", cls: "bg-rose-400/15 text-rose-300" },
};

export default function Home() {
  const { state, start, reply, cancel, reset } = useResearch();
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");

  const isIdle = state.phase === "idle";
  const isRunning = ["reviewing", "running", "awaiting_input"].includes(state.phase);
  const finished = ["done", "cancelled", "error"].includes(state.phase);
  const status = STATUS_LABEL[state.phase];

  const submitQuestion = () => {
    const q = question.trim();
    if (q.length < 3) return;
    setQuestion("");
    start(q);
  };

  const submitAnswer = () => {
    const a = answer.trim();
    if (!a) return;
    setAnswer("");
    reply(a);
  };

  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col px-4 sm:px-6">
      {/* Header */}
      <header className="sticky top-0 z-20 -mx-4 mb-2 border-b border-white/5 bg-[#07080d]/70 px-4 py-3 backdrop-blur-xl sm:-mx-6 sm:px-6">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-sky-400 to-violet-500 text-base font-black text-[#07080d]">
              L
            </div>
            <div>
              <div className="text-sm font-semibold tracking-tight">Lumen</div>
              <div className="-mt-0.5 text-[11px] text-zinc-500">Multi-agent research</div>
            </div>
          </div>
          <div className="flex items-center gap-2.5">
            <span className={`rounded-full px-3 py-1 text-xs font-medium ${status.cls}`}>
              {status.text}
            </span>
            {isRunning && (
              <button
                onClick={cancel}
                className="rounded-full border border-rose-400/30 bg-rose-500/10 px-3 py-1 text-xs font-medium text-rose-300 transition hover:bg-rose-500/20"
              >
                Stop
              </button>
            )}
            {finished && (
              <button
                onClick={() => {
                  reset();
                  setAnswer("");
                }}
                className="rounded-full border border-white/15 bg-white/5 px-3 py-1 text-xs font-medium text-zinc-200 transition hover:bg-white/10"
              >
                New research
              </button>
            )}
            {state.reportReady && state.sessionId && (
              <a
                href={reportUrl(state.sessionId)}
                target="_blank"
                rel="noopener"
                className="rounded-full bg-gradient-to-r from-emerald-400 to-teal-300 px-3.5 py-1 text-xs font-bold text-[#06251b] transition hover:brightness-95"
              >
                ↓ PDF
              </a>
            )}
          </div>
        </div>
      </header>

      {isIdle ? (
        /* ---------- Hero / landing ---------- */
        <main className="flex flex-1 flex-col items-center justify-center py-10 text-center">
          <div className="mb-3 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs text-zinc-400">
            Powered by AG2 · GPT-4o · Claude
          </div>
          <h1 className="max-w-3xl text-4xl font-semibold leading-tight tracking-tight sm:text-5xl">
            Ask anything. Watch a team of{" "}
            <span className="gradient-text">AI agents research it</span> for you.
          </h1>
          <p className="mt-4 max-w-xl text-pretty text-zinc-400">
            A Researcher, Organizer, Critic and Report Generator collaborate in real time —
            every fact is sourced, and you get a downloadable, fully-cited report.
          </p>

          <div className="mt-8 w-full max-w-2xl">
            <div className="glass flex items-end gap-2 p-2.5">
              <textarea
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    submitQuestion();
                  }
                }}
                rows={1}
                placeholder="What would you like to research?"
                className="max-h-40 flex-1 resize-none bg-transparent px-3 py-2.5 text-[15px] text-zinc-100 placeholder:text-zinc-500 focus:outline-none"
              />
              <button
                onClick={submitQuestion}
                disabled={question.trim().length < 3}
                className="flex h-11 items-center gap-1.5 rounded-xl bg-gradient-to-r from-sky-400 to-violet-500 px-5 text-sm font-semibold text-[#07080d] transition enabled:hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Research →
              </button>
            </div>
            <div className="mt-4 flex flex-wrap justify-center gap-2">
              {EXAMPLES.map((ex) => (
                <button
                  key={ex}
                  onClick={() => start(ex)}
                  className="rounded-full border border-white/10 bg-white/[0.03] px-3.5 py-1.5 text-left text-xs text-zinc-400 transition hover:border-white/20 hover:text-zinc-200"
                >
                  {ex}
                </button>
              ))}
            </div>
          </div>

          {/* Agent lineup */}
          <div className="mt-14 grid w-full max-w-3xl grid-cols-2 gap-3 sm:grid-cols-4">
            {PIPELINE.map((a) => (
              <div key={a.key} className="card p-4 text-left">
                <div className={`mb-1.5 h-1.5 w-8 rounded-full ${a.dot}`} />
                <div className="text-sm font-medium text-zinc-100">{a.label}</div>
                <div className="mt-0.5 text-[11px] text-zinc-500">{a.role}</div>
              </div>
            ))}
          </div>
        </main>
      ) : (
        /* ---------- Active session ---------- */
        <main className="grid flex-1 grid-cols-1 gap-6 py-4 lg:grid-cols-[300px_1fr]">
          <aside className="lg:sticky lg:top-20 lg:h-fit">
            <AgentRail
              current={state.current}
              maxStage={state.maxStage}
              finished={state.phase === "done"}
              confidence={state.confidence}
            />
          </aside>

          <section className="min-w-0">
            <Timeline items={state.items} indicator={state.indicator} sources={state.sources} />

            {/* HITL clarify panel */}
            {state.phase === "awaiting_input" && state.clarifyQuestions && (
              <div className="fadeup mt-5 rounded-2xl border border-fuchsia-400/30 bg-fuchsia-500/[0.07] p-5">
                <div className="mb-1 flex items-center gap-2 text-sm font-semibold text-fuchsia-200">
                  <span>✦</span> A quick clarification
                </div>
                <p className="mb-3 text-sm text-zinc-400">
                  To research this well, could you answer:
                </p>
                <ul className="mb-3 space-y-1.5">
                  {state.clarifyQuestions.map((q, i) => (
                    <li key={i} className="flex gap-2 text-sm text-zinc-200">
                      <span className="text-fuchsia-300">{i + 1}.</span>
                      {q}
                    </li>
                  ))}
                </ul>
                <div className="flex items-end gap-2">
                  <textarea
                    value={answer}
                    onChange={(e) => setAnswer(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        submitAnswer();
                      }
                    }}
                    rows={2}
                    placeholder="Type your answer…"
                    className="max-h-40 flex-1 resize-none rounded-xl border border-white/10 bg-black/30 px-3.5 py-2.5 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-fuchsia-400/40 focus:outline-none"
                  />
                  <button
                    onClick={submitAnswer}
                    disabled={!answer.trim()}
                    className="h-11 rounded-xl bg-gradient-to-r from-fuchsia-400 to-violet-500 px-5 text-sm font-semibold text-[#07080d] transition enabled:hover:brightness-110 disabled:opacity-40"
                  >
                    Send
                  </button>
                </div>
              </div>
            )}

            {/* Report ready card */}
            {state.phase === "done" && state.reportReady && state.sessionId && (
              <div className="fadeup mt-5 flex flex-col items-center rounded-2xl border border-emerald-400/30 bg-gradient-to-b from-emerald-400/10 to-transparent p-7 text-center">
                <div className="text-3xl">📑</div>
                <h3 className="mt-2 text-lg font-semibold">Your research report is ready</h3>
                <p className="mt-1 text-sm text-zinc-400">
                  Full write-up with a cited references section.
                </p>
                <a
                  href={reportUrl(state.sessionId)}
                  target="_blank"
                  rel="noopener"
                  className="mt-4 rounded-xl bg-gradient-to-r from-emerald-400 to-teal-300 px-6 py-2.5 text-sm font-bold text-[#06251b] transition hover:brightness-95"
                >
                  ↓ Download PDF
                </a>
              </div>
            )}
          </section>
        </main>
      )}

      <footer className="py-5 text-center text-[11px] text-zinc-600">
        Sources via Tavily · arXiv · the open web. Every claim is traceable.
      </footer>
    </div>
  );
}
