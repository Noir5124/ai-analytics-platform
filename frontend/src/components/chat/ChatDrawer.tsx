import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { KeyboardEvent as ReactKeyboardEvent } from "react";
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

  const panelRef = useRef<HTMLElement>(null);
  const [shown, setShown] = useState(false);

  // Escape closes; focus moves into the drawer on open and returns to the opener on close.
  useEffect(() => {
    if (!open) return;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    panelRef.current?.focus();
    const frame = requestAnimationFrame(() => setShown(true));
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      cancelAnimationFrame(frame);
      setShown(false);
      document.removeEventListener("keydown", onKey);
      if (opener?.isConnected) opener.focus();
    };
  }, [open, onClose]);

  // Tab cycles inside the drawer.
  const trapTab = (e: ReactKeyboardEvent<HTMLElement>) => {
    if (e.key !== "Tab" || !panelRef.current) return;
    const items = Array.from(
      panelRef.current.querySelectorAll<HTMLElement>("button:not([disabled]), textarea:not([disabled])"),
    );
    if (items.length === 0) {
      e.preventDefault();
      return;
    }
    const first = items[0];
    const last = items[items.length - 1];
    const active = document.activeElement;
    if (e.shiftKey && (active === first || active === panelRef.current)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && active === last) {
      e.preventDefault();
      first.focus();
    }
  };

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

  // Portalled to <body> so no transformed or blurred ancestor can offset the fixed panel.
  return createPortal(
    <>
      <div aria-hidden="true" onClick={onClose} className="fixed inset-0 z-30 bg-ink/40 md:hidden" />
      <aside
        ref={panelRef}
        role="dialog"
        aria-label="Assistant"
        tabIndex={-1}
        onKeyDown={trapTab}
        className={`fixed inset-y-0 right-0 z-40 flex w-full flex-col bg-surface/[.94] shadow-pop backdrop-blur-md focus:outline-none md:w-[420px] md:rounded-l-2xl md:border-l md:border-line motion-safe:transition-transform motion-safe:duration-200 motion-safe:ease-[cubic-bezier(.2,.8,.2,1)] ${
          shown ? "translate-x-0" : "motion-safe:translate-x-full"
        }`}
      >
        <header className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
          <div>
            <h2 className="text-[16px] font-semibold leading-6 text-ink">Assistant</h2>
            <p className="text-[13px] leading-5 text-ink-2">{SUBTITLE}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close assistant"
            className="rounded-lg p-1.5 text-ink-2 transition-colors hover:bg-surface-2 hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
          >
            <X className="h-5 w-5" strokeWidth={1.75} aria-hidden="true" />
          </button>
        </header>

        {status.data && !configured ? (
          <SetupNotice reason={status.data.reason} />
        ) : status.isError || session.isError ? (
          <p className="p-5 text-[14px] leading-[22px] text-ink-2">The assistant couldn&apos;t be loaded. Close and reopen it to try again.</p>
        ) : loading ? (
          <div className="space-y-3 p-5">
            <Skeleton className="h-10 w-3/4" />
            <Skeleton className="h-10 w-1/2" />
          </div>
        ) : (
          <>
            <div ref={listRef} className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
              {messages.length === 0 && pending === null && (
                <div className="space-y-3">
                  <p className="text-[13px] leading-5 text-ink-2">Ask about this run. For example:</p>
                  <div className="flex flex-col gap-1.5">
                    {starters.map((q) => (
                      <button
                        key={q}
                        type="button"
                        onClick={() => void send(q)}
                        className="rounded-lg border border-line px-3 py-2 text-left text-[14px] leading-[22px] text-ink transition-colors hover:bg-surface-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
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
            <div className="space-y-2 border-t border-line px-5 py-4">
              <Composer
                value={draft}
                onChange={setDraft}
                onSend={() => void send(draft)}
                disabled={pending !== null || !sessionId}
                blocked={failure?.canRetry === false}
              />
              {failure && (
                <p role="alert" className="flex items-center justify-between gap-2 text-[13px] leading-5 text-ink-2">
                  <span>{failure.text}</span>
                  {failure.canRetry && (
                    <button
                      type="button"
                      onClick={() => void send(draft)}
                      className="font-medium text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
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
    </>,
    document.body,
  );
}
