import { Link, NavLink } from "react-router-dom";
import {
  BarChart3,
  Database,
  LayoutDashboard,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  PlusCircle,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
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
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/datasets", label: "Datasets", icon: Database },
];

const ITEM_BASE =
  "relative flex h-9 items-center gap-3 rounded-lg text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";

function itemClass(collapsed: boolean, active: boolean): string {
  const state = active
    ? "bg-primary-soft text-primary before:absolute before:inset-y-1.5 before:left-0 before:w-0.5 before:rounded-full before:bg-primary"
    : "text-ink-2 hover:bg-surface-2 hover:text-ink";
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
      className={`w-full cursor-not-allowed text-ink-3 ${itemClass(collapsed, false).replace("text-ink-2 hover:bg-surface-2 hover:text-ink", "")}`}
    >
      <MessageSquare className="h-5 w-5 shrink-0" aria-hidden="true" />
      {!collapsed && <span className="truncate">Chat</span>}
    </button>
  );
}

export function Sidebar({ collapsed, onToggle, recentRuns = [] }: SidebarProps) {
  const ToggleIcon = collapsed ? PanelLeftOpen : PanelLeftClose;
  const toggleLabel = collapsed ? "Expand sidebar" : "Collapse sidebar";

  return (
    <aside
      className={`sticky top-0 flex h-screen shrink-0 flex-col border-r border-line bg-surface/75 backdrop-blur-md transition-[width] duration-200 ${
        collapsed ? "w-16" : "w-[248px]"
      }`}
    >
      <div className={`flex h-14 items-center ${collapsed ? "justify-center" : "justify-between px-4"}`}>
        {!collapsed && (
          <Link to="/new" className="flex items-center gap-2 text-sm font-semibold tracking-tight text-ink">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-primary text-on-primary">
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
          className="rounded-lg p-2 text-ink-2 transition-colors hover:bg-surface-2 hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <ToggleIcon className="h-5 w-5" strokeWidth={1.75} aria-hidden="true" />
        </button>
      </div>

      <div className="px-3 pt-1">
        <Link
          to="/new"
          title="New analysis"
          aria-label={collapsed ? "New analysis" : undefined}
          className={`flex h-9 items-center justify-center gap-2 rounded-lg bg-primary text-sm font-medium text-on-primary transition-colors hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-canvas ${
            collapsed ? "px-0" : "px-3"
          }`}
        >
          <PlusCircle className="h-5 w-5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          {!collapsed && <span>New analysis</span>}
        </Link>
      </div>

      <nav aria-label="Main" className="space-y-1 px-3 pt-4">
        {NAV.map((item) => (
          <NavItem key={item.to} {...item} collapsed={collapsed} />
        ))}
        <ChatItem run={recentRuns.find((r) => isFinished(r.status))} collapsed={collapsed} />
      </nav>

      <div className="min-h-0 flex-1 overflow-y-auto px-3 pt-6">
        {!collapsed && (
          <section aria-labelledby="recent-runs-heading">
            <h2 id="recent-runs-heading" className="mb-2 px-3 text-xs font-medium text-ink-3">
              Recent runs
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
                        `relative flex items-start gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                          isActive
                            ? "bg-primary-soft text-primary before:absolute before:inset-y-2 before:left-0 before:w-0.5 before:rounded-full before:bg-primary"
                            : "text-ink hover:bg-surface-2"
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

    </aside>
  );
}
