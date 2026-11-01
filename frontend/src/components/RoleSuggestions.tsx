import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { getChatStatus } from "../lib/chat";
import { suggestRoles } from "../lib/datasets";
import type { RoleSuggestion } from "../lib/datasets";
import { roleLabel } from "../lib/roles";
import { Button } from "./ui/Button";

interface Props {
  datasetId: string;
  /** Sets the column's role in the page's pending overrides; nothing is saved here. */
  onAccept: (column: string, role: string) => void;
  /** The other column that already holds this single-column role (counting unsaved picks), if any. */
  heldBy?: (column: string, role: string) => string | undefined;
  /** Section title and help text; the "Suggest roles" action sits right-aligned beside it. */
  header?: ReactNode;
}

export function RoleSuggestions({ datasetId, onAccept, heldBy, header }: Props) {
  const [configured, setConfigured] = useState(false);
  const [busy, setBusy] = useState(false);
  const [rows, setRows] = useState<RoleSuggestion[] | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let live = true;
    getChatStatus()
      .then((s) => live && setConfigured(s.configured))
      .catch(() => live && setConfigured(false));
    return () => {
      live = false;
    };
  }, []);

  const run = async () => {
    setBusy(true);
    setError(false);
    try {
      setRows((await suggestRoles(datasetId)).suggestions);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  };

  const drop = (column: string) =>
    setRows((r) => (r ?? []).filter((x) => x.column !== column));

  return (
    <div className="space-y-3">
      {(header || configured) && (
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">{header}</div>
          {configured && (
            <Button variant="secondary" onClick={run} disabled={busy}>
              {busy ? "Thinking…" : "Suggest roles with AI"}
            </Button>
          )}
        </div>
      )}
      {error && (
        <p className="text-xs text-danger">
          Couldn&apos;t get suggestions. Please try again.
        </p>
      )}
      {rows && rows.length === 0 && (
        <p className="text-xs text-ink-2">
          No suggestions: the remaining columns don&apos;t match a known role.
        </p>
      )}
      {rows && rows.length > 0 && (
        <ul
          aria-label="Suggested roles"
          className="solid-inset divide-y divide-line rounded-xl border border-line"
        >
          {rows.map((s) => {
            const holder = heldBy?.(s.column, s.role);
            return (
              <li
                key={s.column}
                className="flex items-center justify-between gap-3 px-3 py-2 text-sm"
              >
                <div className="min-w-0">
                  <p className="text-ink">
                    <span className="font-medium">{s.column}</span>{" "}
                    <span className="text-ink-2">→</span>{" "}
                    {roleLabel(s.role)}
                  </p>
                  <p className="text-xs text-ink-2">{s.reason}</p>
                  {holder && (
                    <p className="text-xs text-ink-2">
                      {roleLabel(s.role)} is already used by {holder}. Change
                      that column first.
                    </p>
                  )}
                </div>
                <div className="flex shrink-0 gap-1">
                  <Button
                    variant="secondary"
                    aria-label={`Accept ${s.column}`}
                    disabled={Boolean(holder)}
                    onClick={() => {
                      onAccept(s.column, s.role);
                      drop(s.column);
                    }}
                  >
                    Accept
                  </Button>
                  <Button
                    variant="ghost"
                    aria-label={`Dismiss ${s.column}`}
                    onClick={() => drop(s.column)}
                  >
                    Dismiss
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
