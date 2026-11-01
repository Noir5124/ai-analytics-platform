import { Info } from "lucide-react";

export function SetupNotice({ reason }: { reason?: string | null }) {
  return (
    <div className="flex gap-3 p-5 text-[14px] leading-[22px] text-ink-2">
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-ink-3" strokeWidth={1.75} aria-hidden="true" />
      <div className="space-y-1">
        <p className="font-medium text-ink">The assistant isn&apos;t set up yet.</p>
        <p>
          Add an LLM provider and key to <code className="rounded-md bg-surface-2 px-1 py-0.5 font-mono text-[0.875em]">.env</code> (see README).
        </p>
        {reason && <p>{reason}</p>}
      </div>
    </div>
  );
}
