// Shared types mirroring the backend's AgentMessage websocket schema.

export type EventType =
  | "message"
  | "thinking"
  | "tool_running"
  | "tool_call"
  | "tool_result"
  | "confidence"
  | "clarify"
  | "sources"
  | "status"
  | "error"
  | "done"
  | "cancelled";

export interface CitationRef {
  citation_id: number;
  title: string;
  url: string;
  source_type: string;
}

export interface AgentEvent {
  type: EventType;
  agent: string;
  content: string;
  questions?: string[];
  sources?: CitationRef[];
  timestamp?: string;
  report_ready?: boolean;
}

export type SourceMap = Record<number, CitationRef>;

export type Phase =
  | "idle"
  | "reviewing"
  | "awaiting_input"
  | "running"
  | "done"
  | "cancelled"
  | "error";

export interface AgentMeta {
  key: string;
  label: string;
  role: string;
  // tailwind colour tokens
  accent: string; // text/border accent
  glow: string; // shadow colour
  dot: string; // bg for status dot
}

// The four pipeline agents, in order, plus auxiliary speakers.
export const PIPELINE: AgentMeta[] = [
  {
    key: "Researcher",
    label: "Researcher",
    role: "Gathers & sources facts",
    accent: "text-sky-300 border-sky-400/40",
    glow: "shadow-[0_0_30px_-8px_rgba(56,189,248,0.6)]",
    dot: "bg-sky-400",
  },
  {
    key: "Organizer",
    label: "Organizer",
    role: "Structures the draft",
    accent: "text-violet-300 border-violet-400/40",
    glow: "shadow-[0_0_30px_-8px_rgba(167,139,250,0.6)]",
    dot: "bg-violet-400",
  },
  {
    key: "Critic",
    label: "Critic",
    role: "Reviews & scores (Claude)",
    accent: "text-amber-300 border-amber-400/40",
    glow: "shadow-[0_0_30px_-8px_rgba(251,191,36,0.6)]",
    dot: "bg-amber-400",
  },
  {
    key: "ReportGenerator",
    label: "Report Generator",
    role: "Compiles the PDF",
    accent: "text-emerald-300 border-emerald-400/40",
    glow: "shadow-[0_0_30px_-8px_rgba(52,211,153,0.6)]",
    dot: "bg-emerald-400",
  },
];

export const AGENT_LABELS: Record<string, string> = {
  Researcher: "Researcher",
  Organizer: "Organizer",
  Critic: "Critic",
  ReportGenerator: "Report Generator",
  Admin: "Tools",
  Clarifier: "Clarifier",
  system: "System",
};

export function agentLabel(name: string): string {
  return AGENT_LABELS[name] ?? name;
}

export const STAGE_INDEX: Record<string, number> = {
  Researcher: 0,
  Admin: 0, // tool execution belongs to the research stage
  Organizer: 1,
  Critic: 2,
  ReportGenerator: 3,
};
