"use client";

import { useCallback, useReducer, useRef } from "react";

import { cancelSession, sendReply, startResearch, WS_BASE } from "./api";
import { AgentEvent, Phase, SourceMap, STAGE_INDEX } from "./types";

export interface TimelineItem {
  id: string;
  type: AgentEvent["type"];
  agent: string;
  content: string;
  timestamp?: string;
}

export interface Indicator {
  agent: string;
  kind: "thinking" | "tool";
  tool?: string;
}

export interface Confidence {
  score: number;
  threshold: number;
  loop: number;
  max: number;
}

interface State {
  phase: Phase;
  sessionId: string | null;
  items: TimelineItem[];
  indicator: Indicator | null;
  confidence: Confidence | null;
  clarifyQuestions: string[] | null;
  reportReady: boolean;
  error: string | null;
  current: number | null; // active pipeline stage
  maxStage: number; // furthest stage reached
  sources: SourceMap; // citation_id -> reference, for clickable [n] markers
}

const initialState: State = {
  phase: "idle",
  sessionId: null,
  items: [],
  indicator: null,
  confidence: null,
  clarifyQuestions: null,
  reportReady: false,
  error: null,
  current: null,
  maxStage: -1,
  sources: {},
};

type Action =
  | { kind: "reset" }
  | { kind: "started"; sessionId: string; question: string }
  | { kind: "event"; ev: AgentEvent }
  | { kind: "userReply"; text: string };

let idSeq = 0;
const nextId = () => `it-${Date.now()}-${idSeq++}`;

function stageFor(agent: string): number | undefined {
  return STAGE_INDEX[agent];
}

function reducer(state: State, action: Action): State {
  switch (action.kind) {
    case "reset":
      return { ...initialState };

    case "started":
      return {
        ...initialState,
        phase: "reviewing",
        sessionId: action.sessionId,
        items: [
          { id: nextId(), type: "message", agent: "You", content: action.question },
        ],
      };

    case "userReply":
      return {
        ...state,
        phase: "running",
        clarifyQuestions: null,
        items: [
          ...state.items,
          { id: nextId(), type: "message", agent: "You", content: action.text },
        ],
      };

    case "event": {
      const ev = action.ev;
      const next: State = { ...state };

      // Track pipeline progress from any agent-attributed event.
      const stage = stageFor(ev.agent);
      if (stage !== undefined && ev.type !== "status") {
        next.current = stage;
        next.maxStage = Math.max(state.maxStage, stage);
      }

      // Clear transient indicator on any concrete event (except the silent
      // sources map update, which is not a visible turn).
      if (ev.type !== "thinking" && ev.type !== "tool_running" && ev.type !== "sources") {
        next.indicator = null;
      }

      switch (ev.type) {
        case "thinking":
          next.indicator = { agent: ev.agent, kind: "thinking" };
          if (state.phase === "reviewing" || state.phase === "awaiting_input")
            next.phase = "running";
          return next;

        case "tool_running":
          next.indicator = { agent: ev.agent, kind: "tool", tool: ev.content };
          next.phase = "running";
          return next;

        case "clarify":
          next.phase = "awaiting_input";
          next.clarifyQuestions = ev.questions && ev.questions.length ? ev.questions : [ev.content];
          return next;

        case "sources": {
          const map: SourceMap = { ...state.sources };
          for (const ref of ev.sources ?? []) map[ref.citation_id] = ref;
          next.sources = map;
          return next; // not a timeline item
        }

        case "confidence": {
          const [score, threshold, loop, max] = ev.content.split("|").map((n) => parseInt(n, 10));
          next.confidence = { score, threshold, loop, max };
          next.items = [
            ...state.items,
            {
              id: nextId(),
              type: "confidence",
              agent: ev.agent,
              content: ev.content,
              timestamp: ev.timestamp,
            },
          ];
          return next;
        }

        case "status":
          if (/started/i.test(ev.content)) next.phase = "running";
          next.items = [
            ...state.items,
            { id: nextId(), type: "status", agent: ev.agent, content: ev.content, timestamp: ev.timestamp },
          ];
          return next;

        case "done":
          next.phase = "done";
          next.reportReady = !!ev.report_ready;
          next.current = null;
          next.maxStage = 3;
          next.items = [
            ...state.items,
            { id: nextId(), type: "done", agent: ev.agent, content: ev.content, timestamp: ev.timestamp },
          ];
          return next;

        case "cancelled":
          next.phase = "cancelled";
          next.current = null;
          next.items = [
            ...state.items,
            { id: nextId(), type: "cancelled", agent: ev.agent, content: ev.content, timestamp: ev.timestamp },
          ];
          return next;

        case "error":
          next.phase = "error";
          next.error = ev.content;
          next.current = null;
          next.items = [
            ...state.items,
            { id: nextId(), type: "error", agent: ev.agent, content: ev.content, timestamp: ev.timestamp },
          ];
          return next;

        default:
          // message / tool_call / tool_result
          next.items = [
            ...state.items,
            {
              id: nextId(),
              type: ev.type,
              agent: ev.agent,
              content: ev.content,
              timestamp: ev.timestamp,
            },
          ];
          return next;
      }
    }

    default:
      return state;
  }
}

export function useResearch() {
  const [state, dispatch] = useReducer(reducer, initialState);
  const wsRef = useRef<WebSocket | null>(null);

  const connect = useCallback((sessionId: string) => {
    const ws = new WebSocket(`${WS_BASE}/ws/${sessionId}`);
    wsRef.current = ws;
    ws.onmessage = (e) => {
      try {
        const ev = JSON.parse(e.data) as AgentEvent;
        dispatch({ kind: "event", ev });
        if (ev.type === "done" || ev.type === "error" || ev.type === "cancelled") {
          ws.close();
        }
      } catch {
        /* ignore malformed frames */
      }
    };
    ws.onerror = () => {
      dispatch({ kind: "event", ev: { type: "error", agent: "system", content: "Connection error." } });
    };
  }, []);

  const start = useCallback(
    async (question: string) => {
      if (wsRef.current) wsRef.current.close();
      try {
        const sessionId = await startResearch(question);
        dispatch({ kind: "started", sessionId, question });
        connect(sessionId);
      } catch (err) {
        dispatch({
          kind: "event",
          ev: { type: "error", agent: "system", content: (err as Error).message },
        });
      }
    },
    [connect],
  );

  const reply = useCallback(
    async (text: string) => {
      if (!state.sessionId) return;
      dispatch({ kind: "userReply", text });
      try {
        await sendReply(state.sessionId, text);
      } catch (err) {
        dispatch({
          kind: "event",
          ev: { type: "error", agent: "system", content: (err as Error).message },
        });
      }
    },
    [state.sessionId],
  );

  const cancel = useCallback(async () => {
    if (state.sessionId) await cancelSession(state.sessionId);
  }, [state.sessionId]);

  const reset = useCallback(() => {
    if (wsRef.current) wsRef.current.close();
    dispatch({ kind: "reset" });
  }, []);

  return { state, start, reply, cancel, reset };
}
