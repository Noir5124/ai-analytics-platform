import { useCallback, useState } from "react";
import { Outlet } from "react-router-dom";
import { useRecentRuns } from "../../lib/runs";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";

const STORAGE_KEY = "sidebar:collapsed";

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

export function AppShell() {
  const { data: recentRuns } = useRecentRuns();
  const [collapsed, setCollapsed] = useState(readCollapsed);

  const toggle = useCallback(() => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(STORAGE_KEY, String(next));
      } catch {
        // storage unavailable; state still works for this session
      }
      return next;
    });
  }, []);

  return (
    <div className="flex min-h-screen bg-white font-sans text-primary-900">
      <Sidebar collapsed={collapsed} onToggle={toggle} recentRuns={recentRuns} />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <main className="flex-1 p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
