import type { ChatMessage } from "../../lib/chat";

interface Props {
  message: Pick<ChatMessage, "role" | "content"> & Partial<Pick<ChatMessage, "citations" | "unverified">>;
  onCite?: (tab: string) => void;
}

export function MessageBubble({ message, onCite }: Props) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <p className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl bg-primary-100 px-3.5 py-2 text-sm text-primary-900">
          {message.content}
        </p>
      </div>
    );
  }
  const citations = message.citations ?? [];
  const unverified = message.unverified ?? [];
  return (
    <div className="max-w-[92%] space-y-2">
      <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-primary-900">{message.content}</p>
      {(citations.length > 0 || unverified.length > 0) && (
        <div className="flex flex-wrap items-center gap-1.5">
          {citations.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => onCite?.(c.tab)}
              className="rounded-full border border-frost-dark bg-white px-2.5 py-0.5 text-xs text-primary-700 transition-colors hover:bg-frost-light focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
            >
              {c.label}
            </button>
          ))}
          {unverified.length > 0 && (
            <span
              title={`Not found in this run's results: ${unverified.join(", ")}`}
              className="rounded-full bg-muted-100 px-2 py-0.5 text-xs text-muted-700"
            >
              Unverified
            </span>
          )}
        </div>
      )}
    </div>
  );
}
