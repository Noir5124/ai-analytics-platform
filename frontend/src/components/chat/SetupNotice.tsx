export function SetupNotice({ reason }: { reason?: string | null }) {
  return (
    <div className="space-y-1 p-4 text-sm text-ink">
      <p className="font-medium text-ink">The assistant isn&apos;t set up yet.</p>
      <p>
        Add an LLM provider and key to <code className="rounded bg-surface-2 px-1 py-0.5 text-xs">.env</code> (see README).
      </p>
      {reason && <p className="text-ink-2">{reason}</p>}
    </div>
  );
}
