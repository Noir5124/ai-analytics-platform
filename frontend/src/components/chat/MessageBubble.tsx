import type { ChatMessage } from "../../lib/chat";
import { Markdown } from "./Markdown";

interface Props {
  message: Pick<ChatMessage, "role" | "content"> & Partial<Pick<ChatMessage, "citations" | "unverified">>;
  onCite?: (tab: string) => void;
}

const chip = "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium";

export function MessageBubble({ message, onCite }: Props) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <p className="max-w-[85%] whitespace-pre-wrap break-words [overflow-wrap:anywhere] rounded-2xl bg-primary-soft px-3.5 py-2 text-[14px] leading-[22px] text-ink">
          {message.content}
        </p>
      </div>
    );
  }
  const citations = message.citations ?? [];
  const unverified = message.unverified ?? [];
  return (
    <div className="space-y-3">
      <div className="break-words text-[16px] leading-[26px] text-ink [overflow-wrap:anywhere]">
        <Markdown text={message.content} />
      </div>
      {(citations.length > 0 || unverified.length > 0) && (
        <div className="flex flex-wrap items-center gap-1.5">
          {citations.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => onCite?.(c.tab)}
              className={`${chip} bg-primary-soft text-primary transition-colors hover:bg-surface-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary`}
            >
              {c.label}
            </button>
          ))}
          {unverified.length > 0 && (
            <span
              title={`Not found in this run's results: ${unverified.join(", ")}`}
              className={`${chip} bg-warning-soft text-warning`}
            >
              Unverified
            </span>
          )}
        </div>
      )}
    </div>
  );
}
