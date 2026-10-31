import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../lib/api";
import { createSession, getChatStatus, listMessages, listSessions, newestSession, sendMessage } from "../../lib/chat";
import type { ChatMessage } from "../../lib/chat";
import { chatStarters } from "../../lib/chatStarters";
import { Skeleton } from "../ui/Skeleton";
import { Composer } from "./Composer";
import { MessageBubble } from "./MessageBubble";
import { SetupNotice } from "./SetupNotice";

interface Props {
  runId: string;
  open: boolean;
  results?: Record<string, unknown>;
  onClose: () => void;
  /** Called with the results tab a citation points to. */
  onCite: (tab: string) => void;
}

const SUBTITLE = "Answers use only this run's computed results.";

/** What the user sees for a failed send, and whether sending again can help. */
function describeError(err: unknown): { text: string; canRetry: boolean } {
  if (err instanceof ApiError) {
    if (err.status === 503) return { text: "The assistant isn't set up yet.", canRetry: false };
    if (err.status === 429) return { text: "Too many requests right now. Wait a moment, then retry.", canRetry: true };
  }
  return { text: "The assistant couldn't answer. Your message is still in the box.", canRetry: true };
}

export function ChatDrawer({ runId, open, results, onClose, onCite }: Props) {
  const status = useQuery({ queryKey: ["chat", "status"], queryFn: getChatStatus, enabled: open, staleTime: 60_000 });
  const configured = status.data?.configured === true;
  const session = useQuery({
    queryKey: ["chat", "session", runId],
    enabled: open && configured,
    staleTime: Infinity,
    gcTime: 0,
    queryFn: async () => {
      const existing = newestSession(await listSessions(runId));
      const s = existing ?? (await createSession(runId));
      return { id: s.id, messages: existing ? await listMessages(s.id) : [] };
    },
  });
  const sessionId = session.data?.id;

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (session.data) setMessages(session.data.messages);
  }, [session.data]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, pending]);

  if (!open) return null;

  const send = async (text: string) => {
    const content = text.trim();
    if (!sessionId || !content || pending !== null) return;
    setPending(content);
    setError(null);
    setDraft("");
    try {
      const answer = await sendMessage(sessionId, content);
      const user: ChatMessage = { id: `local-${Date.now()}`, role: "user", content, citations: [], unverified: [], created_at: new Date().toISOString() };
      setMessages((prev) => [...prev, user, answer]);
    } catch (err) {
      setError(err);
      setDraft(content);
    } finally {
      setPending(null);
    }
  };

  const failure = error ? describeError(error) : null;
  const starters = chatStarters(results);
  const loading = status.isLoading || (configured && session.isLoading);

  return (
    <aside
      role="dialog"
      aria-label="Assistant"
      className="fixed inset-y-0 right-0 z-40 flex w-full flex-col border-l border-frost-dark bg-white shadow-xl md:w-[420px]"
    >
      <header className="flex items-start justify-between gap-3 border-b border-frost px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-primary-900">Assistant</h2>
          <p className="text-xs text-muted-700">{SUBTITLE}</p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close assistant"
          className="rounded-xl p-1.5 text-primary-700 transition-colors hover:bg-frost-light focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </header>

      {status.data && !configured ? (
        <SetupNotice reason={status.data.reason} />
      ) : status.isError || session.isError ? (
        <p className="p-4 text-sm text-muted-700">The assistant couldn&apos;t be loaded. Close and reopen it to try again.</p>
      ) : loading ? (
        <div className="space-y-3 p-4">
          <Skeleton className="h-10 w-3/4" />
          <Skeleton className="h-10 w-1/2" />
        </div>
      ) : (
        <>
          <div ref={listRef} className="flex-1 space-y-4 overflow-y-auto px-4 py-4">
            {messages.length === 0 && pending === null && (
              <div className="space-y-2">
                <p className="text-sm text-muted-700">Ask about this run. For example:</p>
                <div className="flex flex-wrap gap-2">
                  {starters.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => void send(q)}
                      className="rounded-full border border-frost-dark bg-white px-3 py-1.5 text-left text-sm text-primary-700 transition-colors hover:bg-frost-light focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m) => (
              <MessageBubble key={m.id} message={m} onCite={onCite} />
            ))}
            {pending !== null && (
              <>
                <MessageBubble message={{ role: "user", content: pending }} />
                <div aria-label="Assistant is typing" className="space-y-2">
                  <Skeleton className="h-3 w-48" />
                  <Skeleton className="h-3 w-32" />
                </div>
              </>
            )}
          </div>
          <div className="space-y-2 border-t border-frost px-4 py-3">
            <Composer
              value={draft}
              onChange={setDraft}
              onSend={() => void send(draft)}
              disabled={pending !== null || !sessionId}
              blocked={failure?.canRetry === false}
            />
            {failure && (
              <p role="alert" className="flex items-center justify-between gap-2 text-xs text-muted-700">
                <span>{failure.text}</span>
                {failure.canRetry && (
                  <button
                    type="button"
                    onClick={() => void send(draft)}
                    className="font-medium text-primary-700 underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
                  >
                    Retry
                  </button>
                )}
              </p>
            )}
          </div>
        </>
      )}
    </aside>
  );
}
