import type { ReactNode } from "react";
import { BarChart3, Moon, Sun } from "lucide-react";
import { useTheme } from "../theme/ThemeProvider";
import { AuthPreview } from "./AuthPreview";

const BENEFITS = [
  "Clean and check your data automatically.",
  "See the KPIs that matter for your niche.",
  "Ask what-if questions and get plain answers.",
];

function Logo() {
  return (
    <div className="flex items-center gap-2.5">
      <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-on-primary">
        <BarChart3 className="h-5 w-5" aria-hidden="true" />
      </div>
      <p className="text-sm font-semibold text-ink">AI Analytics Platform</p>
    </div>
  );
}

function ThemeSwitch() {
  const { resolved, toggle } = useTheme();
  const next = resolved === "dark" ? "light" : "dark";
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={`Switch to ${next} theme`}
      className="absolute right-4 top-4 flex h-9 w-9 items-center justify-center rounded-full text-ink-2 transition-colors hover:bg-surface-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-canvas"
    >
      {resolved === "dark" ? <Sun className="h-4 w-4" aria-hidden="true" /> : <Moon className="h-4 w-4" aria-hidden="true" />}
    </button>
  );
}

export function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <main className="relative min-h-screen font-sans lg:grid lg:grid-cols-12">
      <ThemeSwitch />
      <div className="flex items-center justify-center p-4 pt-16 lg:col-span-7 lg:p-8">
        <div className="w-full max-w-[400px] space-y-6">
          <div className="lg:hidden">
            <Logo />
          </div>
          <div className="card space-y-6 rounded-xl p-8" style={{ ["--card-alpha" as string]: 0.94 }}>
            <div className="space-y-1">
              <h1 className="text-2xl font-semibold text-ink">{title}</h1>
              <p className="text-sm text-ink-2">{subtitle}</p>
            </div>
            {children}
            {footer}
          </div>
        </div>
      </div>
      <aside data-testid="auth-brand" className="hidden items-center p-8 lg:order-first lg:col-span-5 lg:flex">
        <div className="card w-full space-y-8 rounded-xl p-8">
          <Logo />
          <h2 className="text-[40px] font-semibold leading-[46px] tracking-[-0.02em] text-ink">Understand your business data</h2>
          <ul className="space-y-2 text-sm text-ink-2">
            {BENEFITS.map((b) => (
              <li key={b}>{b}</li>
            ))}
          </ul>
          <AuthPreview />
          <p className="text-xs text-ink-3">Your files are encrypted and the assistant never sees raw rows.</p>
        </div>
      </aside>
    </main>
  );
}
