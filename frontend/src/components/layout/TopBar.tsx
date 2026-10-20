import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { ChevronDown, LogOut } from "lucide-react";
import { useAuth } from "../../auth/AuthProvider";

const TITLES: Record<string, string> = {
  "/new": "New Analysis",
  "/datasets": "Datasets",
  "/dashboard": "Dashboard",
  "/settings": "Settings & Privacy",
};

export function TopBar() {
  const { user, logout } = useAuth();
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const title = TITLES[pathname] ?? "AI Analytics Platform";
  const initial = (user?.full_name || user?.email || "?").charAt(0).toUpperCase();

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <header className="sticky top-0 z-10 flex h-14 items-center justify-between border-b border-frost-dark bg-white/70 px-6 backdrop-blur">
      <h1 className="text-base font-semibold tracking-tight text-primary-900">{title}</h1>
      <div ref={menuRef} className="relative">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-haspopup="menu"
          aria-expanded={open}
          className="flex items-center gap-2 rounded-xl px-2 py-1.5 text-sm text-primary-800 transition-colors hover:bg-frost-light focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-primary text-sm font-medium text-white" aria-hidden="true">
            {initial}
          </span>
          <span className="hidden max-w-[10rem] truncate font-medium sm:block">{user?.full_name}</span>
          <ChevronDown className="h-4 w-4 text-muted-600" aria-hidden="true" />
        </button>
        {open && (
          <div role="menu" className="absolute right-0 mt-2 w-64 rounded-xl border border-frost bg-white p-2 shadow-lg">
            <div className="px-3 py-2">
              <p className="truncate text-sm font-medium text-primary-900">{user?.full_name}</p>
              <p className="truncate text-xs text-muted-700">{user?.email}</p>
            </div>
            <div className="my-1 border-t border-frost" />
            <button
              type="button"
              role="menuitem"
              onClick={() => void logout()}
              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-primary-800 transition-colors hover:bg-frost-light focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
              Log out
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
