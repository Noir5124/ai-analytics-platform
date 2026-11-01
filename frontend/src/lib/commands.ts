import type { LucideIcon } from "lucide-react";
import { BarChart3, Database, FolderClock, LayoutDashboard, LogOut, MessageSquare, MoonStar, PlusCircle, Settings, Table2 } from "lucide-react";
import { nicheLabel } from "./datasets";
import type { RunSummary } from "./runs";

export type CommandGroup = "Navigate" | "Recent runs" | "Results tabs" | "Actions";

export interface Command {
  id: string;
  group: CommandGroup;
  label: string;
  hint?: string;
  keywords?: string[];
  icon?: LucideIcon;
  run(): void;
}

export interface CommandContext {
  navigate(to: string): void;
  runs: RunSummary[];
  currentRunId: string | null;
  tabs: { id: string; label: string }[];
  toggleTheme(): void;
  logout(): void;
  openAssistant: (() => void) | null;
}

export const GROUP_ORDER: CommandGroup[] = ["Navigate", "Recent runs", "Results tabs", "Actions"];

export function buildCommands(ctx: CommandContext): Command[] {
  const nav = (id: string, label: string, to: string, icon: LucideIcon, keywords?: string[]): Command => ({
    id,
    group: "Navigate",
    label,
    icon,
    keywords,
    run: () => ctx.navigate(to),
  });
  const cmds: Command[] = [
    nav("nav:dashboard", "Dashboard", "/dashboard", LayoutDashboard),
    nav("nav:datasets", "Datasets", "/datasets", Database, ["uploads", "files"]),
    nav("nav:new", "New analysis", "/new", PlusCircle, ["upload", "start"]),
    nav("nav:settings", "Settings and privacy", "/settings", Settings, ["appearance", "delete"]),
  ];
  for (const run of ctx.runs) {
    cmds.push({
      id: `run:${run.id}`,
      group: "Recent runs",
      label: `Run: ${run.dataset_name}`,
      hint: nicheLabel(run.niches[0] ?? "other"),
      icon: FolderClock,
      keywords: ["results", run.dataset_name],
      run: () => ctx.navigate(`/runs/${run.id}`),
    });
  }
  if (ctx.currentRunId) {
    const id = ctx.currentRunId;
    for (const tab of ctx.tabs) {
      cmds.push({
        id: `tab:${tab.id}`,
        group: "Results tabs",
        label: tab.label,
        icon: tab.id === "overview" ? BarChart3 : Table2,
        run: () => ctx.navigate(`/runs/${id}?tab=${tab.id}`),
      });
    }
  }
  cmds.push({
    id: "action:theme",
    group: "Actions",
    label: "Toggle theme",
    icon: MoonStar,
    keywords: ["dark", "light", "appearance"],
    run: ctx.toggleTheme,
  });
  if (ctx.openAssistant) {
    cmds.push({ id: "action:assistant", group: "Actions", label: "Ask the assistant", icon: MessageSquare, keywords: ["chat"], run: ctx.openAssistant });
  }
  cmds.push({ id: "action:logout", group: "Actions", label: "Log out", icon: LogOut, keywords: ["sign out"], run: ctx.logout });
  return cmds;
}

function score(c: Command, q: string): number {
  const label = c.label.toLowerCase();
  if (label.startsWith(q)) return 4;
  if (label.split(/[\s:_\-./]+/).some((w) => w.startsWith(q))) return 3;
  if (label.includes(q)) return 2;
  let i = 0;
  for (const ch of label) if (ch === q[i]) i++;
  if (i === q.length) return 1;
  if ((c.keywords ?? []).some((k) => k.toLowerCase().includes(q))) return 1;
  return 0;
}

export function rankCommands(commands: Command[], query: string): Command[] {
  const q = query.trim().toLowerCase();
  if (!q) {
    return GROUP_ORDER.flatMap((g) => commands.filter((c) => c.group === g));
  }
  return commands
    .map((c, i) => ({ c, i, s: score(c, q) }))
    .filter((x) => x.s > 0)
    .sort((a, b) => b.s - a.s || a.i - b.i)
    .map((x) => x.c);
}
