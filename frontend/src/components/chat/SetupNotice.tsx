export function SetupNotice({ reason }: { reason?: string | null }) {
  return (
    <div className="space-y-1 p-4 text-sm text-primary-800">
      <p className="font-medium text-primary-900">The assistant isn&apos;t set up yet.</p>
      <p>
        Add an LLM provider and key to <code className="rounded bg-frost-light px-1 py-0.5 text-xs">.env</code> (see README).
      </p>
      {reason && <p className="text-muted-700">{reason}</p>}
    </div>
  );
}
