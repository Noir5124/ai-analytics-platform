import type { ReactNode } from "react";

/** A bar of actions that stays at the bottom of the viewport while its content scrolls. */
export function StickyBar({ children }: { children: ReactNode }) {
  return (
    <div
      role="region"
      aria-label="Actions"
      className="sticky bottom-4 z-10 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface/95 px-4 py-3 shadow-pop"
    >
      {children}
    </div>
  );
}
