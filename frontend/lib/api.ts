// Backend API helpers. The backend runs on its own port (default :8000).

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") || "http://localhost:8000";

export const WS_BASE = API_BASE.replace(/^http/, "ws");

export async function startResearch(question: string): Promise<string> {
  const res = await fetch(`${API_BASE}/research`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Request failed (${res.status})`);
  }
  const data = await res.json();
  return data.session_id as string;
}

export async function sendReply(sessionId: string, text: string): Promise<void> {
  const res = await fetch(`${API_BASE}/sessions/${sessionId}/reply`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Reply failed (${res.status})`);
  }
}

export async function cancelSession(sessionId: string): Promise<void> {
  await fetch(`${API_BASE}/sessions/${sessionId}/cancel`, { method: "POST" });
}

export function reportUrl(sessionId: string): string {
  return `${API_BASE}/report/${sessionId}`;
}
