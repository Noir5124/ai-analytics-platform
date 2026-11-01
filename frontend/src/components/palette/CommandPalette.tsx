import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useMatch, useNavigate } from "react-router-dom";
import { useAuth } from "../../auth/AuthProvider";
import { buildCommands, GROUP_ORDER, rankCommands, type Command } from "../../lib/commands";
import { useRecentRuns } from "../../lib/runs";
import { useTheme } from "../../theme/ThemeProvider";
import { usePalette } from "./PaletteProvider";

export function CommandPalette() {
  const { open } = usePalette();
  return open ? <PaletteDialog /> : null;
}

function PaletteDialog() {
  const { setOpen, assistant, tabs } = usePalette();
  const navigate = useNavigate();
  const { logout } = useAuth();
  const { toggle } = useTheme();
  const { data: runs } = useRecentRuns();
  const match = useMatch("/runs/:id");
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const previous = useRef<HTMLElement | null>(document.activeElement as HTMLElement | null);
  const listId = useId();
  const titleId = useId();

  const close = () => setOpen(false);
  const runId = match?.params.id ?? null;

  const results = useMemo(() => {
    const cmds = buildCommands({
      navigate,
      runs: runs ?? [],
      currentRunId: runId,
      tabs,
      toggleTheme: toggle,
      logout: () => void logout(),
      openAssistant: runId && assistant ? assistant : null,
    });
    return rankCommands(cmds, query);
  }, [navigate, runs, runId, tabs, toggle, logout, assistant, query]);

  useEffect(() => {
    inputRef.current?.focus();
    const prev = previous.current;
    return () => prev?.focus?.();
  }, []);

  useEffect(() => setActive(0), [query]);
  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.scrollIntoView?.({ block: "nearest" });
  }, [active]);

  const choose = (c: Command | undefined) => {
    if (!c) return;
    close();
    c.run();
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close();
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      if (results.length) setActive((a) => (a + 1) % results.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (results.length) setActive((a) => (a - 1 + results.length) % results.length);
    } else if (e.key === "Enter") {
      if (e.nativeEvent.isComposing) return;
      e.preventDefault();
      choose(results[active]);
    } else if (e.key === "Tab") {
      e.preventDefault(); // the input is the only focus stop
      inputRef.current?.focus();
    }
  };

  const optionId = (i: number) => `${listId}-opt-${i}`;
  const groups = GROUP_ORDER.map((g) => ({ g, items: results.filter((c) => c.group === g) })).filter((x) => x.items.length > 0);

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center px-4 pt-[15vh]" onKeyDown={onKeyDown}>
      <div className="absolute inset-0 bg-ink/30" onMouseDown={close} aria-hidden="true" />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="relative w-full max-w-[560px] overflow-hidden rounded-2xl border border-line bg-surface/[0.94] shadow-pop backdrop-blur-md"
      >
        <h2 id={titleId} className="sr-only">
          Search or jump to
        </h2>
        <input
          ref={inputRef}
          role="combobox"
          aria-expanded={results.length > 0}
          aria-controls={listId}
          aria-activedescendant={results.length ? optionId(active) : undefined}
          aria-autocomplete="list"
          aria-label="Search or jump to"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search pages, runs and actions"
          className="h-12 w-full border-b border-line bg-transparent px-4 text-sm text-ink placeholder:text-ink-3 focus:outline-none"
        />
        <div ref={listRef} id={listId} role="listbox" aria-label="Results" className="max-h-[50vh] overflow-y-auto p-2">
          {results.length === 0 && <p className="px-3 py-6 text-center text-sm text-ink-2">No results</p>}
          {groups.map(({ g, items }) => (
            <div key={g} role="group" aria-label={g}>
              <p className="px-3 pb-1 pt-2 text-xs font-medium text-ink-3">{g}</p>
              {items.map((c) => {
                const i = results.indexOf(c);
                const Icon = c.icon;
                return (
                  <div
                    key={c.id}
                    id={optionId(i)}
                    role="option"
                    aria-selected={i === active}
                    onMouseMove={() => i !== active && setActive(i)}
                    onClick={() => choose(c)}
                    className={`flex h-9 cursor-pointer items-center gap-3 rounded-lg px-3 text-sm ${
                      i === active ? "bg-primary-soft text-primary" : "text-ink"
                    }`}
                  >
                    {Icon && <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />}
                    <span className="min-w-0 flex-1 truncate">{c.label}</span>
                    {c.hint && <span className="shrink-0 text-xs text-ink-3">{c.hint}</span>}
                  </div>
                );
              })}
            </div>
          ))}
        </div>
        <p className="border-t border-line px-4 py-2 text-xs text-ink-3">Arrow keys to move, Enter to choose, Esc to close</p>
      </div>
    </div>
  );
}
