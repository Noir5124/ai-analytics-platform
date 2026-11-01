import { Send } from "lucide-react";
import type { FormEvent, KeyboardEvent } from "react";

interface Props {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  disabled?: boolean;
  /** Blocks sending entirely (for example when the assistant is not set up). */
  blocked?: boolean;
}

export const MAX_MESSAGE = 2000;

export function Composer({ value, onChange, onSend, disabled = false, blocked = false }: Props) {
  const canSend = !disabled && !blocked && value.trim().length > 0;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (canSend) onSend();
  };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (canSend) onSend();
    }
  };
  return (
    <form onSubmit={submit} className="space-y-1.5">
      <div className="flex items-end gap-2">
        <textarea
          aria-label="Message"
          rows={2}
          maxLength={MAX_MESSAGE}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKey}
          placeholder="Ask about this run"
          className="min-h-[2.75rem] flex-1 resize-none rounded-lg border border-line-strong bg-surface-2 px-3 py-2 text-[14px] leading-[22px] text-ink placeholder:text-ink-3 focus-visible:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        />
        <button
          type="submit"
          aria-label="Send"
          disabled={!canSend}
          className="rounded-lg bg-primary p-2.5 text-on-primary transition-colors hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-surface disabled:cursor-not-allowed disabled:bg-surface-2 disabled:text-ink-3"
        >
          <Send className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
        </button>
      </div>
      <p className="text-xs text-ink-3">Enter to send, Shift+Enter for a new line</p>
    </form>
  );
}
