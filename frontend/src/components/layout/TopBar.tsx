import { Search } from "lucide-react";
import { usePalette } from "../palette/PaletteProvider";
import { AccountMenu } from "./AccountMenu";
import { Breadcrumbs } from "./Breadcrumbs";
import { ThemeToggle } from "./ThemeToggle";

function shortcutHint(): string {
  const mac = typeof navigator !== "undefined" && /mac/i.test(navigator.platform);
  return mac ? "Cmd K" : "Ctrl K";
}

export function TopBar() {
  const { setOpen } = usePalette();
  return (
    <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-4 border-b border-line bg-surface/75 px-4 backdrop-blur-md md:px-8">
      <Breadcrumbs />
      <div className="flex shrink-0 items-center gap-2">
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-label="Search or jump to"
          className="flex h-9 items-center gap-2 rounded-lg border border-line-strong bg-surface-2 px-3 text-sm text-ink-3 transition-colors hover:text-ink-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-canvas md:w-56"
        >
          <Search className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span className="hidden flex-1 text-left md:block">Search or jump to</span>
          <kbd className="hidden rounded border border-line bg-surface px-1.5 text-xs text-ink-3 md:block">{shortcutHint()}</kbd>
        </button>
        <ThemeToggle />
        <AccountMenu />
      </div>
    </header>
  );
}
