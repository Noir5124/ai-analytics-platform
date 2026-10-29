import { Link, NavLink } from "react-router-dom";
import {
  BarChart3,
  Database,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  PlusCircle,
  ShieldCheck,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useAuth } from "../../auth/AuthProvider";
import { nicheLabel, relativeTime } from "../../lib/datasets";
import { isFinished } from "../../lib/runs";
import type { RunSummary } from "../../lib/runs";
import { RunStatusDot } from "../runs/RunStatusDot";
import { EmptyState } from "../ui/EmptyState";

interface SidebarProps {
  collapsed: boolean;
  onToggle: () => void;
  recentRuns?: RunSummary[];
}

const NAV: { to: string; label: string; icon: LucideIcon }[] = [
  { to: "/new", label: "New Analysis", icon: PlusCircle },
  { to: "/datasets", label: "Datasets", icon: Database },
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
];

const ITEM_BASE =
  "flex items-center gap-3 rounded-xl py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300";

function itemClass(collapsed: boolean, active: boolean): string {
  const state = active ? "bg-primary-500 text-white" : "text-primary-800 hover:bg-white/60";
  return `${ITEM_BASE} ${collapsed ? "justify-center px-0" : "px-3"} ${state}`;
}

function NavItem({ to, label, icon: Icon, collapsed }: { to: string; label: string; icon: LucideIcon; collapsed: boolean }) {
  return (
    <NavLink
      to={to}
      title={label}
      aria-label={collapsed ? label : undefined}
      className={({ isActive }) => itemClass(collapsed, isActive)}
    >
      <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />
      {!collapsed && <span className="truncate">{label}</span>}
    </NavLink>
  );
}

function ChatItem({ run, collapsed }: { run: RunSummary | undefined; collapsed: boolean }) {
  if (run) return <NavItem to={`/runs/${run.id}?chat=1`} label="Chat" icon={MessageSquare} collapsed={collapsed} />;
  return (
    <button
      type="button"
      aria-disabled="true"
      title="Run an analysis first"
      aria-label={collapsed ? "Chat (run an analysis first)" : undefined}
      onClick={(e) => e.preventDefault()}
      className={`w-full cursor-not-allowed text-muted ${itemClass(collapsed, false).replace("text-primary-800 hover:bg-white/60", "")}`}
    >
      <MessageSquare className="h-5 w-5 shrink-0" aria-hidden="true" />
      {!collapsed && <span className="truncate">Chat</span>}
    </button>
  );
}

export function Sidebar({ collapsed, onToggle, recentRuns = [] }: SidebarProps) {
  const { logout } = useAuth();
  const ToggleIcon = collapsed ? PanelLeftOpen : PanelLeftClose;
  const toggleLabel = collapsed ? "Expand sidebar" : "Collapse sidebar";

  return (
    <aside
      className={`sticky top-0 flex h-screen shrink-0 flex-col border-r border-frost-dark bg-frost/60 backdrop-blur transition-[width] duration-200 ${
        collapsed ? "w-[72px]" : "w-64"
      }`}
    >
      <div className={`flex h-14 items-center ${collapsed ? "justify-center" : "justify-between px-4"}`}>
        {!collapsed && (
          <Link to="/new" className="flex items-center gap-2 text-sm font-semibold tracking-tight text-primary-900">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-primary text-white">
              <BarChart3 className="h-4 w-4" aria-hidden="true" />
            </span>
            AI Analytics
          </Link>
        )}
        <button
          type="button"
          onClick={onToggle}
          aria-label={toggleLabel}
          aria-expanded={!collapsed}
          title={toggleLabel}
          className="rounded-xl p-2 text-primary-700 transition-colors hover:bg-white/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300"
        >
          <ToggleIcon className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      <nav aria-label="Main" className="space-y-1 px-3 pt-2">
        {NAV.map((item) => (
          <NavItem key={item.to} {...item} collapsed={collapsed} />
        ))}
        <ChatItem run={recentRuns.find((r) => isFinished(r.status))} collapsed={collapsed} />
      </nav>

      <div className="min-h-0 flex-1 overflow-y-auto px-3 pt-6">
        {!collapsed && (
          <section aria-labelledby="recent-runs-heading">
            <h2 id="recent-runs-heading" className="mb-2 px-3 text-xs font-semibold uppercase tracking-wide text-muted-700">
              Recent Runs
            </h2>
            {recentRuns.length === 0 ? (
              <EmptyState title="No analyses yet" description="Completed runs will show up here." />
            ) : (
              <ul className="space-y-1">
                {recentRuns.map((run) => (
                  <li key={run.id}>
                    <NavLink
                      to={`/runs/${run.id}`}
                      className={({ isActive }) =>
                        `flex items-start gap-2.5 rounded-xl px-3 py-2 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-300 ${
                          isActive ? "bg-primary-500 text-white" : "text-primary-800 hover:bg-white/60"
                        }`
                      }
                    >
                      {({ isActive }) => (
                        <>
                          <span className="mt-1.5">
                            <RunStatusDot status={run.status} active={isActive} />
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="block truncate font-medium">{run.dataset_name}</span>
                            <span className="block truncate text-xs opacity-75">
                              {nicheLabel(run.niches[0] ?? "other")} · {relativeTime(run.created_at)}
                            </span>
                          </span>
                        </>
                      )}
                    </NavLink>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
      </div>

      <div className="space-y-1 border-t border-frost-dark px-3 py-3">
        <NavItem to="/settings" label="Settings & Privacy" icon={ShieldCheck} collapsed={collapsed} />
        <button
          type="button"
          onClick={() => void logout()}
          title="Log out"
          aria-label={collapsed ? "Log out" : undefined}
          className={`w-full ${itemClass(collapsed, false)}`}
        >
          <LogOut className="h-5 w-5 shrink-0" aria-hidden="true" />
          {!collapsed && <span>Log out</span>}
        </button>
      </div>
    </aside>
  );
}
