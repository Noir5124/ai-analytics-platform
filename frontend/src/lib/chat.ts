import { apiFetch } from "./api";

export interface ChatStatus {
  configured: boolean;
  provider: string | null;
  model: string | null;
  reason: string | null;
}

export interface ChatSession {
  id: string;
  run_id: string;
  provider: string;
  created_at: string;
}

export interface Citation {
  id: string;
  label: string;
  tab: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  unverified: string[];
  created_at: string;
}

export const getChatStatus = () => apiFetch<ChatStatus>("/api/chat/status");
export const listSessions = (runId: string) => apiFetch<ChatSession[]>(`/api/runs/${runId}/chat/sessions`);
export const createSession = (runId: string) =>
  apiFetch<ChatSession>(`/api/runs/${runId}/chat/sessions`, { method: "POST" });
export const listMessages = (sessionId: string) => apiFetch<ChatMessage[]>(`/api/chat/sessions/${sessionId}/messages`);
export const sendMessage = (sessionId: string, content: string) =>
  apiFetch<ChatMessage>(`/api/chat/sessions/${sessionId}/messages`, { method: "POST", body: JSON.stringify({ content }) });

/** The newest session of the list, if any. */
export const newestSession = (sessions: ChatSession[]): ChatSession | undefined =>
  [...sessions].sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
